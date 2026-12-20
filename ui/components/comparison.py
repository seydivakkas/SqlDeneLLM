"""Mod (E0/E1/deneysel E2) ve model A/B yan yana karşılaştırma bileşenleri."""

from __future__ import annotations

import time
from typing import Any

import pandas as pd
import streamlit as st

from arayuz import tema as theme
from sqldene import calisma_zamani as runtime, rag_motoru as rag, sorgu_orkestratoru as orkestrator
from ui.components.rag_panel import render_context_panel
from ui.state import active_dsn, active_modes, hazirlik_to_ui, memo_used

MODE_LABELS: dict[str, str] = {
    "E0": "E0 · Yalnız Qwen",
    "E1": "E1 · Qwen + RAG",
    "E2": "E2 · Qwen + RAG + MeMo (Deneysel)",
}


def run_comparison(
    question: str,
    catalog_data: dict[str, Any] | None = None,
    model: str | None = None,
) -> dict[str, dict[str, Any]]:
    """Aynı soruyu aktif modlarda (varsayılan E0/E1; bayrak açıksa E2 dahil) üretir (çalıştırmaz)."""
    modes = active_modes()
    services = runtime.check_services(dsn=active_dsn())
    gate = runtime.inspect_question(
        question,
        catalog_data=catalog_data,
        use_llm_fallback=bool(services["ollama"]),
        model=model,
        ollama_url=runtime.DEFAULT_OLLAMA_URL,
    )
    if gate["status"] != "OK":
        return {m: {**gate, "elapsed": 0.0} for m in modes}

    results: dict[str, dict[str, Any]] = {}
    progress = st.progress(0.0, text="Karşılaştırma başlıyor...")
    for i, mode in enumerate(modes):
        progress.progress(i / max(1, len(modes)), text=f"{MODE_LABELS[mode]} için SQL üretiliyor...")
        start = time.perf_counter()
        if services["ollama"]:
            haz = orkestrator.sorgu_hazirla(
                question,
                mode=mode,
                catalog_data=catalog_data,
                dsn=active_dsn(),
                model=model,
                gate_result=gate,
            )
            res = hazirlik_to_ui(haz)
        else:
            res = {
                "status": "MODEL_UNAVAILABLE",
                "reason": "Ollama kapalı; yalnızca RAG bağlamı karşılaştırılıyor.",
                "context": rag.retrieve(question, live_schema=catalog_data, mode=mode),
            }
        res["elapsed"] = round(time.perf_counter() - start, 2)
        results[mode] = res
    progress.progress(1.0, text="Karşılaştırma tamamlandı.")
    return results


def run_model_ab(
    question: str,
    mode: str,
    model_a: str,
    model_b: str,
    catalog_data: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Aynı soru ve bağlam üzerinde iki farklı Ollama modelini yan yana kıyaslar."""
    services = runtime.check_services(dsn=active_dsn())
    gate = runtime.inspect_question(
        question,
        catalog_data=catalog_data,
        use_llm_fallback=bool(services["ollama"]),
        model=model_a,
        ollama_url=runtime.DEFAULT_OLLAMA_URL,
    )
    if gate["status"] != "OK":
        return {model_a: {**gate, "elapsed": 0.0}, model_b: {**gate, "elapsed": 0.0}}

    out: dict[str, dict[str, Any]] = {}
    for m_name in (model_a, model_b):
        start = time.perf_counter()
        if services["ollama"]:
            haz = orkestrator.sorgu_hazirla(
                question,
                mode=mode,
                catalog_data=catalog_data,
                dsn=active_dsn(),
                model=m_name,
                gate_result=gate,
            )
            res = hazirlik_to_ui(haz)
        else:
            res = {
                "status": "MODEL_UNAVAILABLE",
                "reason": f"{m_name} için Ollama sunucusu kapalı.",
            }
        res["elapsed"] = round(time.perf_counter() - start, 2)
        out[m_name] = res
    return out


def render_comparison(results: dict[str, dict[str, Any]], catalog_data: dict[str, Any] | None = None) -> None:
    """Aktif mod (E0/E1 veya bayrak açıksa E0/E1/E2) sonuçlarını yan yana gösterir."""
    header = " vs ".join(results.keys()) if results else "E0 vs E1"
    st.subheader(f"🔍 {header} Karşılaştırması")
    cols = st.columns(max(1, len(results)))
    for col, (mode, res) in zip(cols, results.items()):
        with col:
            with st.container(border=True):
                st.markdown(f"**{MODE_LABELS[mode]}**")
                status = res.get("status", "—")
                ok = status == "SQL_READY"
                st.markdown(theme.chip(status, "ok" if ok else "warn") + theme.chip(f"{res.get('elapsed', 0)} sn"), unsafe_allow_html=True)
                if res.get("sql"):
                    st.code(res["sql"], language="sql")
                    val = res.get("validation") or runtime.validate(res["sql"], catalog_data=catalog_data)
                    if val.get("valid"):
                        st.caption(f"✅ SQLGlot geçti · Tablolar: {', '.join(val.get('tables', []))}")
                    else:
                        st.caption(f"❌ {val.get('error', '')}")
                elif res.get("reason") or res.get("error"):
                    st.info(res.get("reason") or res.get("error"))

                ctx = res.get("context")
                if ctx:
                    tok = ctx.get("token_report", {})
                    st.caption(
                        f"Tablo: {len(ctx.get('schema', {}))} · Kural: {len(ctx.get('business_rules', []))} · "
                        f"Few-shot: {len(ctx.get('few_shot_examples', []))} · Token: {tok.get('estimated_input_tokens', '—')}"
                    )
                    if mode == "E2" and not memo_used(ctx):
                        st.caption("⚠️ MeMo devre dışı / adapter bulunamadı → RAG kurallarına geri düştü.")

                if res.get("sql") and st.button("Bu SQL'i Seç", key=f"pick_{mode}", width="stretch"):
                    st.session_state.pending_sql = res["sql"]
                    st.session_state.pending_ctx = ctx
                    st.session_state.pending_gate = {"status": status, "reason": f"{MODE_LABELS[mode]} çıktısı seçildi; onaylayıp çalıştırabilirsiniz."}
                    st.session_state.mode = mode
                    st.session_state.sql_editor_rev += 1
                    st.rerun()

    ctxs = {m: r.get("context") for m, r in results.items() if r.get("context")}
    if ctxs:
        with st.expander("🧠 Modlara göre Prompt & RAG bağlamını karşılaştır", expanded=False):
            mode_pick = st.radio("İncelenecek mod", list(ctxs.keys()), format_func=lambda m: MODE_LABELS[m], horizontal=True, key="cmp_ctx_mode")
            render_context_panel(ctxs[mode_pick], key_prefix=f"cmp_{mode_pick}", catalog_data=catalog_data)

    valid_sqls = {m: r["sql"] for m, r in results.items() if r.get("sql") and runtime.validate(r["sql"], catalog_data=catalog_data)["valid"]}
    if valid_sqls:
        if st.button(f"✅ Geçerli {len(valid_sqls)} SQL'i Onayla, Çalıştır ve Sonuçları Kıyasla", type="primary"):
            exec_res: dict[str, Any] = {}
            for m, sql in valid_sqls.items():
                try:
                    raw_haz = results[m].get("hazirlik") or {
                        "sorgu_id": orkestrator.yeni_sorgu_id(),
                        "durum": "ONAY_BEKLENIYOR",
                        "orijinal_soru": st.session_state.get("compare_question", ""),
                        "cozumlenmis_soru": st.session_state.get("compare_question", ""),
                        "veri_seti": (catalog_data or {}).get("schema", "lab"),
                        "baglanti_kimligi": orkestrator.baglanti_kimligi_uret(active_dsn()),
                        "sema_surumu": orkestrator.sema_parmak_izi_uret(catalog_data),
                        "uretilen_sql": sql,
                        "onay_parmak_izi": orkestrator.onay_parmak_izi(
                            sql,
                            results[m].get("sorgu_id") or "",
                            orkestrator.baglanti_kimligi_uret(active_dsn()),
                            orkestrator.sema_parmak_izi_uret(catalog_data),
                        ),
                    }
                    y_res = orkestrator.sorgu_yurut(
                        raw_haz,
                        onaylandi=True,
                        onay_parmak_izi=raw_haz.get("onay_parmak_izi"),
                        dsn=active_dsn(),
                        allow_demo=(not active_dsn() and (catalog_data is None or catalog_data.get("schema") == "lab")),
                        catalog_data=catalog_data,
                        gecmise_kaydet=False,
                    )
                    exec_res[m] = y_res.get("yurutme_sonucu") or {
                        "status": y_res.get("eski_durum", "ERROR"),
                        "error": y_res.get("hata", ""),
                        "rows": [],
                        "columns": [],
                        "row_count": 0,
                        "source": "—",
                    }
                except (RuntimeError, ValueError, KeyError, OSError) as exc:
                    exec_res[m] = {"status": "ERROR", "error": str(exc), "rows": [], "columns": [], "row_count": 0, "source": "—"}
            st.session_state.compare_exec = exec_res

    exec_res = st.session_state.get("compare_exec")
    if exec_res:
        from kiyaslama.calistir import equal

        st.markdown("**Çalıştırma sonuçları**")
        modes = list(exec_res.keys())
        summary_rows = []
        for m in modes:
            r = exec_res[m]
            same_as = [o for o in modes if o != m and equal(r.get("rows", []), exec_res[o].get("rows", []), ordered=False)]
            summary_rows.append({
                "Mod": MODE_LABELS[m],
                "Durum": r.get("status"),
                "Satır": r.get("row_count", 0),
                "Kaynak": r.get("source"),
                "Aynı sonucu veren": ", ".join(same_as) or "—",
                "Hata": r.get("error", ""),
            })
        st.dataframe(pd.DataFrame(summary_rows), width="stretch", hide_index=True)
        rcols = st.columns(len(modes))
        for rc, m in zip(rcols, modes):
            with rc:
                st.caption(MODE_LABELS[m])
                r = exec_res[m]
                if r.get("rows"):
                    st.dataframe(pd.DataFrame(r["rows"], columns=r["columns"]), width="stretch", hide_index=True)
                else:
                    st.caption("Sonuç yok.")


def render_model_ab_section(question: str, mode_code: str, active_cat: dict[str, Any]) -> None:
    """İki Ollama modelini yan yana kıyaslama açılır paneli."""
    avail_models = runtime.list_ollama_models()
    with st.expander("⚖️ İki Modeli Yan Yana Karşılaştır (Örn: qwen3.5:4b vs hati-glint-sql)", expanded=False):
        if len(avail_models) < 2:
            st.info(
                "Şu an Ollama'da yalnızca 1 model görünüyor. İkinci bir model (ör. `hati-glint-sql`) "
                "eklediğinizde burada aynı soruda iki modeli yan yana kıyaslayabilirsiniz."
            )
            return
        mc1, mc2, mc3 = st.columns([2, 2, 1])
        m_a = mc1.selectbox("Model A", avail_models, index=0, key="cmp_model_a")
        m_b = mc2.selectbox("Model B", avail_models, index=1, key="cmp_model_b")
        if mc3.button("Kıyasla", type="primary", key="run_model_ab_btn", width="stretch"):
            st.session_state.model_compare_results = run_model_ab(
                question, mode=mode_code, model_a=m_a, model_b=m_b, catalog_data=active_cat
            )
            st.session_state.model_compare_question = question

        ab_res = st.session_state.get("model_compare_results")
        if ab_res and st.session_state.get("model_compare_question") == question:
            ab_cols = st.columns(len(ab_res))
            for col, (m_name, m_out) in zip(ab_cols, ab_res.items()):
                with col:
                    with st.container(border=True):
                        st.markdown(f"**`{m_name}`**")
                        st.markdown(
                            theme.chip(m_out.get("status", "—"), "ok" if m_out.get("status") == "SQL_READY" else "warn")
                            + theme.chip(f"{m_out.get('elapsed', 0)} sn"),
                            unsafe_allow_html=True,
                        )
                        if m_out.get("sql"):
                            st.code(m_out["sql"], language="sql")
                            if st.button("Bu SQL'i Seç", key=f"pick_ab_{m_name}", width="stretch"):
                                st.session_state.pending_sql = m_out["sql"]
                                st.session_state.pending_ctx = m_out.get("context")
                                st.session_state.pending_gate = {"status": m_out["status"], "reason": f"`{m_name}` çıktısı seçildi."}
                                st.session_state.sql_editor_rev += 1
                                st.rerun()
                        elif m_out.get("reason") or m_out.get("error"):
                            st.info(m_out.get("reason") or m_out.get("error"))
