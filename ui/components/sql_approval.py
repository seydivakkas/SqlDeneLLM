"""Güvenlik/netleştirme kartı, SQL önizleme ve orkestratör üzerinden insan onaylı yürütme."""

from __future__ import annotations

import time
from typing import Any

import streamlit as st

from arayuz import tema as theme
from sqldene import (
    bilgi_tabani as knowledge,
    calisma_zamani as runtime,
    konusma_baglami as conv_ctx,
    kural_denetcisi as rule_linter,
    profiller as profiles,
    sorgu_gecmisi as query_hist,
    sorgu_orkestratoru as orkestrator,
)
from sqldene.soru_anlama import soru_tamamlama
from ui.state import memo_used


def heal_pending_sql(bad_sql: str, error: str, catalog_data: dict[str, Any], model: str, mode_code: str) -> None:
    """Düzenleyicideki SQL'i gerçek hata mesajıyla modele geri besleyerek onarır."""
    eff_q = st.session_state.get("last_resolved_question") or st.session_state.question
    with st.spinner("Hatalı SQL ve hata mesajı modele geri besleniyor..."):
        healed = runtime.repair_sql(
            eff_q,
            bad_sql=bad_sql,
            error=error,
            ctx=st.session_state.get("pending_ctx"),
            catalog_data=catalog_data,
            model=model,
            ollama_url=runtime.DEFAULT_OLLAMA_URL,
            max_attempts=2,
            mode=mode_code,
        )
    st.session_state.pending_gate = healed
    st.session_state.last_exec_error = None
    if healed.get("sql"):
        st.session_state.pending_sql = healed["sql"]
        st.session_state.sql_editor_rev += 1
    st.rerun()


def render_gate_and_clarification(question: str, gate_info: dict[str, Any]) -> None:
    """Güvenlik/belirsizlik kapısı durum çiplerini ve etkileşimli netleştirme kartını çizer."""
    chips_html = theme.chip(gate_info["status"], "ok" if gate_info["status"] in {"SQL_READY", "DEMO_REFERENCE"} else "warn")
    r_info = gate_info.get("router")
    if r_info:
        chips_html += theme.chip(f"Router: {r_info.get('mode', '').upper()}", "ok" if r_info.get("mode") == "direct" else "")
    st.write("Durum:", chips_html, unsafe_allow_html=True)
    if r_info and r_info.get("reason"):
        st.caption(f"🧭 {r_info['reason']}")
    if gate_info.get("reason"):
        st.info(gate_info["reason"])
    if gate_info.get("status") != "NEEDS_CLARIFICATION":
        return

    with st.container(border=True):
        kat_lbl = gate_info.get("kategori", "genel") or "genel"
        kaynak_lbl = "Hibrit Model Denetimi" if "llm" in str(gate_info.get("kaynak", "")) else "Kural Kapısı"
        st.subheader(f"❓ Netleştirme Gerekli · `{kat_lbl}` ({kaynak_lbl})")
        st.write(gate_info.get("reason", "Lütfen sorunuzu biraz daha netleştirin."))
        opts = gate_info.get("clarification_options") or []
        if opts:
            st.caption("Aktif veri setinden seçebileceğiniz gerçek seçenekler:")
            opt_cols = st.columns(len(opts))
            for idx_o, opt_txt in enumerate(opts):
                if opt_cols[idx_o].button(opt_txt, key=f"clarify_opt_{idx_o}", width="stretch"):
                    base_q = (st.session_state.get("pending_clarification") or {}).get("original_question") or question
                    st.session_state.question = soru_tamamlama.tamamla(base_q, opt_txt, kategori=kat_lbl)
                    st.session_state.pending_clarification = None
                    st.session_state.auto_preview_trigger = True
                    st.rerun()

        cf1, cf2 = st.columns([4, 1])
        dyn_ph = f"Örn: {opts[0]}" if opts else "Örn: Kullanmak istediğiniz ölçüt, tablo veya dönem"
        free_ans = cf1.text_input("Veya serbest metinle netleştirme cevabı yazın", placeholder=dyn_ph, key="clarify_free_text")
        if cf2.button("✅ Cevabı Uygula", key="clarify_free_btn", width="stretch") and free_ans.strip():
            base_q = (st.session_state.get("pending_clarification") or {}).get("original_question") or question
            st.session_state.question = soru_tamamlama.tamamla(base_q, free_ans.strip(), kategori=kat_lbl)
            st.session_state.pending_clarification = None
            st.session_state.auto_preview_trigger = True
            st.rerun()


def render_sql_preview_card(
    *,
    active_schema: str,
    active_model: str,
    active_cat: dict[str, Any],
    dsn: str | None,
    mode_code: str,
    cross_enabled: bool,
    require_approval: bool,
    followup_enabled: bool,
    turns: list[dict[str, Any]],
    gen_clicked: bool,
) -> None:
    """SQL önizleme, EXPLAIN, iş kuralı denetimi ve orkestratör onaylı yürütme kartı."""
    with st.container(border=True):
        st.subheader("🛡️ SQL Önizleme ve İnsan Onayı Kartı")
        edited_sql = st.text_area(
            "Üretilen SQL (Düzenlerseniz tüm güvenlik ve EXPLAIN denetimleri yeniden çalışır)",
            value=st.session_state.pending_sql,
            height=130,
            key=f"sql_editor_{st.session_state.sql_editor_rev}",
        )
        preview = runtime.summarize_sql_preview(edited_sql, catalog_data=active_cat, ctx=st.session_state.get("pending_ctx"))
        val = runtime.validate(edited_sql, catalog_data=active_cat)
        custom_rules = active_cat.get("business_rules", []) if active_schema != "lab" else None
        lint_warnings = rule_linter.lint_sql(st.session_state.question, edited_sql, schema_name=active_schema, custom_rules=custom_rules)
        explain_res = orkestrator.explain_onizle(edited_sql, dsn=dsn, catalog_data=active_cat) if val["valid"] else {"checked": False, "ok": False}

        st.markdown(f"**Orijinal Soru:** {st.session_state.question}")
        st.markdown(f"**Türkçe Amaç Açıklaması:** {preview['purpose_tr']}")
        pm1, pm2, pm3, pm4 = st.columns(4)
        pm1.metric("Veri Setleri", ", ".join(preview["datasets"]) or active_schema)
        pm2.metric("Tablolar", len(preview["tables"]))
        pm3.metric("Erişim Modu", "SALT OKUNUR")
        pm4.metric("EXPLAIN Maliyet", f"{explain_res.get('total_cost')}" if explain_res.get("checked") else "—")
        st.caption(
            f"**Tablolar:** {', '.join(f'`{t}`' for t in preview['tables']) or '—'} | "
            f"**JOIN:** {', '.join(f'`{j}`' for j in preview['joins']) or 'Yok'} | "
            f"**KPI:** {', '.join(f'`{k}`' for k in preview['kpis']) or 'Yok'}"
        )
        if preview["filters"] or preview["date_ranges"]:
            st.caption(
                f"**Filtreler:** {', '.join(f'`{f}`' for f in preview['filters']) or 'Yok'} | "
                f"**Tarih Aralıkları:** {', '.join(f'`{d}`' for d in preview['date_ranges']) or 'Yok'}"
            )
        with st.expander("📋 Kopyalanabilir SQL ve Ayrıntılı Sütunlar", expanded=False):
            st.code(edited_sql, language="sql")
            st.write("**Sütunlar:**", ", ".join(preview["columns"]) or "—")

        t1, t2, t3, t4, t5 = st.columns(5)
        if t1.button("✨ Biçimlendir", width="stretch"):
            st.session_state.pending_sql = runtime.format_sql(edited_sql)
            st.session_state.sql_editor_rev += 1
            st.rerun()
        if t2.button("📝 Türkçe Açıkla", width="stretch"):
            st.session_state.sql_explanation = runtime.explain_sql_tr(edited_sql)
        if t3.button("🔄 Yeniden Üret", width="stretch"):
            st.session_state.auto_preview_trigger = True
            st.rerun()
        if t4.button("⭐ Few-Shot Kaydet", width="stretch"):
            if not val["valid"]:
                st.error(f"Geçersiz SQL havuza kaydedilemez: {val['error']}")
            else:
                fs_question = st.session_state.get("last_resolved_question") or st.session_state.question
                if active_schema == "lab" and not cross_enabled:
                    saved = knowledge.append_few_shot(question=fs_question, sql=edited_sql, tables=val.get("tables", []), tags=["user_saved", active_schema, mode_code.lower()])
                else:
                    saved = profiles.add_profile_few_shot(active_schema, fs_question, edited_sql, tables=val.get("tables", []))
                favs: list[dict[str, Any]] = st.session_state.get("favorites", [])
                if not any(f["question"] == st.session_state.question and f["sql"] == edited_sql for f in favs):
                    favs.insert(0, {"question": st.session_state.question, "sql": edited_sql, "mode": mode_code})
                    st.session_state.favorites = favs[:25]
                st.success(f"Kaydedildi: `{saved['record']['id']}`.") if saved["saved"] else st.warning(saved["reason"])
        if t5.button("❌ İptal Et", width="stretch"):
            query_hist.append_record(
                question=st.session_state.question, dataset=active_schema, schema=active_schema,
                model=active_model, status="CANCELLED", sql=edited_sql, tables=preview["tables"],
                rag_used=mode_code != "E0", approval_status="iptal_edildi",
            )
            st.session_state.pending_sql = None
            st.session_state.pending_gate = {"status": "CANCELLED", "reason": "Sorgu çalıştırılmadan kullanıcı tarafından iptal edildi."}
            st.rerun()

        if st.session_state.get("sql_explanation"):
            with st.container(border=True):
                st.markdown("**📝 SQL Türkçe Özeti**")
                for bullet in st.session_state.sql_explanation:
                    st.markdown(f"- {bullet}")
        for lw in lint_warnings:
            st.warning(f"⚠️ **İş Kuralı Denetçisi ({lw['code']}):** {lw['message']}")

        if not val["valid"]:
            st.error(f"SQLGlot Doğrulama Hatası: {val['error']}")
            if st.button("🩹 Otomatik Onar (Self-Healing · Max 2 Deneme)", key="self_heal_btn"):
                heal_pending_sql(edited_sql, val["error"], active_cat, active_model, mode_code)
            return

        st.success(f"SQLGlot Güvenlik ve Şema Doğrulaması: GEÇTİ (`{active_schema}` · Salt okunur SELECT)")
        if explain_res.get("checked"):
            if explain_res["ok"]:
                st.caption(f"🛡️ **EXPLAIN Planı:** `{explain_res['node_type']}` · Tahmini Maliyet: `{explain_res['total_cost']}` · Tahmini Satır: `{explain_res['plan_rows']}`")
            else:
                st.error(f"⛔ EXPLAIN Maliyet Kapısı: {explain_res['warning']}")

        should_exec = (not require_approval and gen_clicked) or st.button(
            "✅ Onayla ve Çalıştır →", type="primary", disabled=not explain_res.get("ok", True), key="approve_exec_btn"
        )
        if should_exec and explain_res.get("ok", True):
            _execute_via_orchestrator(
                edited_sql=edited_sql, preview=preview, active_schema=active_schema,
                active_model=active_model, active_cat=active_cat, dsn=dsn,
                mode_code=mode_code, require_approval=require_approval,
                followup_enabled=followup_enabled, turns=turns,
            )

        exec_err = st.session_state.get("last_exec_error")
        if exec_err and exec_err.get("sql") == edited_sql:
            if st.button("🩹 Çalıştırma Hatasını Onar (hata mesajı modele verilir · Max 2 Deneme)", key="exec_heal_btn"):
                heal_pending_sql(edited_sql, exec_err["error"], active_cat, active_model, mode_code)


def _execute_via_orchestrator(
    *,
    edited_sql: str,
    preview: dict[str, Any],
    active_schema: str,
    active_model: str,
    active_cat: dict[str, Any],
    dsn: str | None,
    mode_code: str,
    require_approval: bool,
    followup_enabled: bool,
    turns: list[dict[str, Any]],
) -> None:
    t_exec = time.perf_counter()
    try:
        aktif_haz = st.session_state.get("pending_hazirlik") or {
            "sorgu_id": st.session_state.get("pending_sorgu_id") or orkestrator.yeni_sorgu_id(),
            "durum": "ONAY_BEKLENIYOR",
            "orijinal_soru": st.session_state.question,
            "cozumlenmis_soru": st.session_state.get("last_resolved_question") or st.session_state.question,
            "veri_seti": active_schema,
            "baglanti_kimligi": orkestrator.baglanti_kimligi_uret(dsn),
            "sema_surumu": orkestrator.sema_parmak_izi_uret(active_cat),
            "model": active_model,
            "rag_modu": mode_code,
            "uretilen_sql": edited_sql,
        }
        sql_degisti = " ".join(edited_sql.split()) != " ".join(str(aktif_haz.get("uretilen_sql") or "").split())
        beklenen_iz = (
            orkestrator.onay_parmak_izi(
                edited_sql,
                str(aktif_haz.get("sorgu_id") or ""),
                str(aktif_haz.get("baglanti_kimligi") or ""),
                str(aktif_haz.get("sema_surumu") or ""),
            )
            if sql_degisti
            else (st.session_state.get("pending_onay_parmak_izi") or aktif_haz.get("onay_parmak_izi"))
        )
        ork_res = orkestrator.sorgu_yurut(
            aktif_haz,
            onaylandi=True,
            duzenlenmis_sql=edited_sql if sql_degisti else None,
            onay_parmak_izi=beklenen_iz,
            catalog_data=active_cat,
            dsn=dsn,
            allow_demo=(active_schema == "lab" and not dsn),
            gecmise_kaydet=False,
        )
        exec_ms = int((time.perf_counter() - t_exec) * 1000)
        if not ork_res.get("yurutme_sonucu"):
            raise RuntimeError(ork_res.get("hata") or ork_res.get("durum_aciklamasi") or "Sorgu yürütme reddedildi.")
        res = {
            **ork_res["yurutme_sonucu"],
            "sorgu_id": ork_res.get("sorgu_id"),
            "durum": ork_res.get("durum"),
            "gecisler": ork_res.get("gecisler", []),
        }
        st.session_state.pending_hazirlik = ork_res
        st.session_state.pending_sorgu_id = ork_res.get("sorgu_id")
        st.session_state.last_result = res
        st.session_state.last_sql = edited_sql
        st.session_state.last_question = st.session_state.question
        st.session_state.last_schema = active_schema
        st.session_state.report_chart_type = "auto"
        query_hist.append_record(
            question=st.session_state.question, dataset=", ".join(preview["datasets"]) or active_schema,
            schema=active_schema, model=active_model, status=res["status"], sql=edited_sql,
            tables=preview["tables"], rag_used=mode_code != "E0",
            memo_used=memo_used(st.session_state.get("pending_ctx")), duration_ms=exec_ms,
            row_count=res["row_count"], approval_status="onaylandi" if require_approval else "otomatik_onay",
        )
        if followup_enabled and res["status"] in {"ANSWERED", "NO_DATA"}:
            eff_q = st.session_state.get("last_resolved_question") or st.session_state.question
            turn = conv_ctx.make_turn_record(
                original_question=st.session_state.question, resolved_question=eff_q,
                sql=edited_sql, preview_info=preview, datasets=preview["datasets"], kpis=preview["kpis"],
            )
            st.session_state.conversation_turns = conv_ctx.append_turn(turns, turn)
        st.success(f"Sorgu çalıştırıldı ({res['source']}) — {res['row_count']} satır döndü ({exec_ms} ms).")
    except (RuntimeError, ValueError, KeyError, OSError) as exc:
        exec_ms = int((time.perf_counter() - t_exec) * 1000)
        query_hist.append_record(
            question=st.session_state.question, dataset=active_schema, schema=active_schema,
            model=active_model, status="ERROR", sql=edited_sql, tables=preview["tables"],
            duration_ms=exec_ms, approval_status="hatali", error_category="EXECUTION_ERROR",
        )
        if isinstance(exc, runtime.QueryExecutionError):
            st.session_state.last_exec_error = {"sql": edited_sql, "error": str(exc)}
        st.error(f"Sorgu çalıştırma hatası: {exc}")
