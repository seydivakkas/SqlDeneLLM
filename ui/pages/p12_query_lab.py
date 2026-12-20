"""12 · Türkçe Sorgu Laboratuvarı sayfası."""

from __future__ import annotations

import time
from typing import Any

import streamlit as st

from kiyaslama import senaryolar_100 as scenarios_100
from sqldene import (
    bilgi_tabani as knowledge,
    calisma_zamani as runtime,
    konusma_baglami as conv_ctx,
    rag_motoru as rag,
    sorgu_gecmisi as query_hist,
    sorgu_orkestratoru as orkestrator,
    veri_setleri as datasets,
    zaman_cozumleyici as temporal,
)
from ui.components.comparison import MODE_LABELS, render_comparison, render_model_ab_section, run_comparison
from ui.components.history_panel import render_history_and_favorites, render_result_and_feedback
from ui.components.rag_panel import render_context_panel, render_live_rag_telemetry
from ui.components.sql_approval import render_gate_and_clarification, render_sql_preview_card
from ui.state import active_dsn, active_modes, hazirlik_to_ui, memo_used, page_header


def query_lab() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    active_model = st.session_state.get("active_model", runtime.DEFAULT_MODEL)
    dsn = active_dsn()

    all_xrefs = datasets.list_cross_dataset_relations()
    related_schemas = sorted({
        (r["to_schema"] if r.get("from_schema") == active_schema else r.get("from_schema"))
        for r in all_xrefs
        if r.get("from_schema") == active_schema or r.get("to_schema") == active_schema
    })

    c_opt1, c_opt2, c_opt3 = st.columns([2, 2, 2])
    cross_enabled = c_opt1.checkbox("🔗 Veri Setleri Arası Sorgulama", value=bool(st.session_state.get("cross_query_enabled", False)), key="cross_query_chk")
    st.session_state.cross_query_enabled = cross_enabled
    selected_cross: list[str] = []
    if cross_enabled and related_schemas:
        prev_cross = [s for s in st.session_state.get("cross_selected_schemas", []) if s in related_schemas]
        selected_cross = st.multiselect("Dahil Edilecek İlişkili Veri Setleri", related_schemas, default=prev_cross or related_schemas[:1], key="cross_schemas_multi")
    elif cross_enabled:
        st.warning(f"`{active_schema}` için onaylanmış çapraz veri seti ilişkisi yok.")
    st.session_state.cross_selected_schemas = selected_cross

    active_cat = runtime.build_cross_schema_catalog(active_schema, selected_cross, dsn=dsn) if (cross_enabled and selected_cross) else runtime.live_catalog(dsn=dsn, schema=active_schema)
    followup_enabled = c_opt2.checkbox("💬 Takip Bağlamı (Son 3 Tur)", value=bool(st.session_state.get("followup_enabled", True)), key="followup_enabled_chk")
    require_approval = c_opt3.checkbox("🛡️ Çalıştırmadan önce onay iste", value=bool(st.session_state.get("require_approval", True)), key="require_approval_chk")
    st.session_state.followup_enabled, st.session_state.require_approval = followup_enabled, require_approval

    scope_key = f"{dsn or 'local'}::{active_schema}::{cross_enabled}::{','.join(sorted(selected_cross))}"
    preset_qs = rag.sample_questions_for_catalog(active_cat)
    if st.session_state.get("last_scope_key") != scope_key:
        st.session_state.last_scope_key = scope_key
        st.session_state.conversation_turns, st.session_state.last_resolved_question, st.session_state.pending_clarification = [], "", None
        if not st.session_state.get("auto_preview_trigger"):
            st.session_state.question = preset_qs[0]
            for k in ("pending_sql", "pending_ctx", "pending_gate", "sql_explanation"):
                st.session_state[k] = None

    page_header(
        "12", "Türkçe Sorgu Laboratuvarı (L6–L7)",
        f"Aktif Şema: `{active_schema}` ({len(active_cat.get('tables', {}))} tablo) · Model: `{active_model}` · "
        + ("Çapraz Şema Açık" if (cross_enabled and selected_cross) else "İzole Veri Seti"),
    )

    turns: list[dict[str, Any]] = st.session_state.get("conversation_turns", [])
    if followup_enabled:
        fc_a, fc_b = st.columns([4, 1])
        fc_a.caption(f"💬 Aktif konuşma bağlamı: **{len(turns)} / 3 tur** (`{active_schema}` için saklanıyor)")
        if fc_b.button("🆕 Yeni Konuşma", key="clear_conv_btn", width="stretch"):
            st.session_state.conversation_turns, st.session_state.last_resolved_question = [], ""
            st.session_state.pending_sql = st.session_state.pending_ctx = st.session_state.pending_gate = None
            st.rerun()

    modes = active_modes()
    curr_idx = modes.index(st.session_state.mode) if st.session_state.mode in modes else (1 if len(modes) > 1 else 0)
    mc_left, mc_right = st.columns([2, 1])
    mode_code = mc_left.radio("Deney Modu", [MODE_LABELS[m] for m in modes], index=curr_idx, horizontal=True, key="query_mode_radio").split()[0]
    st.session_state.mode = mode_code
    router_opts = ["auto", "direct", "thinking"]
    router_choice = mc_right.selectbox(
        "Hibrit Mod Yönlendiricisi", router_opts, index=router_opts.index(st.session_state.get("router_mode", "auto")),
        format_func=lambda x: {"auto": "Otomatik (Direct / Thinking)", "direct": "Direct (Hızlı)", "thinking": "Thinking (Derin)"}[x],
        key="query_router_select",
    )
    st.session_state.router_mode = router_choice

    live_ctx = st.session_state.get("pending_ctx")
    if (not live_ctx or live_ctx.get("question") != st.session_state.question or live_ctx.get("schema_name") != active_schema or live_ctx.get("mode") != mode_code) and st.session_state.question.strip():
        live_ctx = rag.retrieve(st.session_state.question, live_schema=active_cat, mode=mode_code)
    if live_ctx:
        render_live_rag_telemetry(live_ctx, mode_code)

    q = st.text_area("Türkçe Sorunuz", value=st.session_state.question, height=90)
    st.session_state.question = q
    if st.session_state.get("last_resolved_question") and st.session_state["last_resolved_question"] != q.strip():
        st.info(f"🔄 **Netleştirilmiş Güncel Soru:** {st.session_state['last_resolved_question']}")
    t_hints = temporal.resolve_temporal(q)
    if t_hints:
        st.info("📅 **Göreli Tarih Çözümleme:** " + " | ".join(f"`{h['expression']}` → `{h['start']} .. {h['end']}`" for h in t_hints))

    cols = st.columns(len(preset_qs))
    for i, pq in enumerate(preset_qs):
        if cols[i].button(f"Örnek {i+1}", key=f"preset_{i}"):
            st.session_state.question, st.session_state.last_resolved_question = pq, ""
            st.session_state.pending_sql = st.session_state.sql_explanation = None
            st.session_state.sql_editor_rev += 1
            st.rerun()

    triggered = st.session_state.pop("auto_preview_trigger", False)
    btn_gen, btn_cmp, btn_clr = st.columns([2, 2, 1])
    gen_clicked = btn_gen.button("SQL Üret ve Önizle (Çalıştırmaz)", type="primary", width="stretch")
    cmp_clicked = btn_cmp.button("🔍 E0 vs E1 vs E2 Yan Yana Karşılaştır" if "E2" in modes else "🔍 E0 vs E1 Yan Yana Karşılaştır", width="stretch")
    if btn_clr.button("🧹 Temizle", width="stretch"):
        st.session_state.question, st.session_state.last_resolved_question = "", ""
        for k in ("pending_sql", "pending_ctx", "pending_gate", "sql_explanation", "compare_results", "compare_exec", "last_result"):
            st.session_state[k] = None
        st.session_state.sql_editor_rev += 1
        st.rerun()

    if cmp_clicked:
        st.session_state.compare_results = run_comparison(q, catalog_data=active_cat, model=active_model)
        st.session_state.compare_question, st.session_state.compare_exec = q, None
    if gen_clicked or triggered:
        _handle_generate(q=q, active_schema=active_schema, active_model=active_model, active_cat=active_cat, dsn=dsn, mode_code=mode_code, router_choice=router_choice, selected_cross=selected_cross, turns=turns, followup_enabled=followup_enabled, require_approval=require_approval)

    if st.session_state.pending_gate:
        render_gate_and_clarification(q, st.session_state.pending_gate)
    if st.session_state.pending_sql:
        render_sql_preview_card(active_schema=active_schema, active_model=active_model, active_cat=active_cat, dsn=dsn, mode_code=mode_code, cross_enabled=cross_enabled, require_approval=require_approval, followup_enabled=followup_enabled, turns=turns, gen_clicked=gen_clicked)
    if st.session_state.get("pending_ctx"):
        with st.expander(f"🧠 Kullanılan RAG & Prompt'u Göster (CB01–CB12) · Mod {st.session_state.pending_ctx.get('mode', mode_code)}", expanded=False):
            render_context_panel(st.session_state.pending_ctx, key_prefix="main", catalog_data=active_cat)
    if st.session_state.get("compare_results") and st.session_state.get("compare_question") == q:
        render_comparison(st.session_state.compare_results, catalog_data=active_cat)
    render_model_ab_section(q, mode_code, active_cat)
    if st.session_state.last_result and st.session_state.last_question == st.session_state.question:
        render_result_and_feedback(active_schema, active_model, active_cat, mode_code)
    render_history_and_favorites()


def _handle_generate(*, q: str, active_schema: str, active_model: str, active_cat: dict[str, Any], dsn: str | None, mode_code: str, router_choice: str, selected_cross: list[str], turns: list[dict[str, Any]], followup_enabled: bool, require_approval: bool) -> None:
    st.session_state.sql_explanation = None
    t_start = time.perf_counter()
    services = runtime.check_services(dsn=dsn)
    active_turns = turns if followup_enabled else []
    f_res = conv_ctx.resolve_followup(q, active_turns, model=active_model, ollama_url=runtime.DEFAULT_OLLAMA_URL if services["ollama"] else None, catalog_data=active_cat)
    eff_question = f_res["resolved_question"]
    st.session_state.last_resolved_question = eff_question if f_res["is_followup"] else ""
    val_matches = runtime.search_cell_values(eff_question, active_cat, dsn=dsn) if services["postgres"] else []
    gate = runtime.inspect_question(eff_question, catalog_data=active_cat, use_llm_fallback=bool(services["ollama"]) and not f_res["is_followup"], model=active_model, ollama_url=runtime.DEFAULT_OLLAMA_URL, has_followup_context=f_res["is_followup"], konusma_turlari=active_turns if f_res["is_followup"] else [], hucre_eslesmeleri=val_matches)
    st.session_state.pending_gate = gate
    if gate["status"] != "OK":
        st.session_state.pending_sql = st.session_state.pending_ctx = None
        st.session_state.pending_clarification = {"original_question": q, "kategori": gate.get("kategori", "genel"), "reason": gate.get("reason", ""), "options": gate.get("clarification_options", []), "kaynak": gate.get("kaynak", "kural_kapisi")} if gate["status"] == "NEEDS_CLARIFICATION" else None
        query_hist.append_record(question=q, dataset=active_schema, schema=active_schema, model=active_model, status=gate["status"], rag_used=mode_code != "E0", duration_ms=int((time.perf_counter() - t_start) * 1000), approval_status="engellendi", error_category=gate.get("route", ""))
        return
    st.session_state.pending_clarification = None
    if services["ollama"]:
        with st.spinner(f"`{active_model}` `{active_schema}` şeması için SQL üretiyor..."):
            haz = orkestrator.sorgu_hazirla(eff_question, mode=mode_code, catalog_data=active_cat, dsn=dsn, model=active_model, router_override=router_choice, value_matches=val_matches, conversation_history=active_turns if f_res["is_followup"] else None, onay_gerekli=require_approval, gate_result=gate, otomatik_onar=True)
            gen = hazirlik_to_ui(haz)
        st.session_state.pending_gate, st.session_state.pending_hazirlik = gen, haz
        st.session_state.pending_sorgu_id, st.session_state.pending_onay_parmak_izi = haz.get("sorgu_id"), haz.get("onay_parmak_izi")
        st.session_state.pending_sql, st.session_state.pending_ctx = gen.get("sql"), gen.get("context")
        st.session_state.sql_editor_rev += 1
        query_hist.append_record(question=q, dataset=", ".join([active_schema, *selected_cross]) if selected_cross else active_schema, schema=active_schema, model=active_model, status=gen.get("status", "—"), sql=gen.get("sql", ""), tables=(gen.get("validation") or {}).get("tables", []), rag_used=mode_code != "E0", memo_used=memo_used(gen.get("context")), duration_ms=int((time.perf_counter() - t_start) * 1000), repair_count=max(0, int(gen.get("attempts", 1)) - 1), approval_status="onay_bekliyor" if gen.get("sql") else "reddedildi", error_category=gen.get("reason", "") if not gen.get("sql") else "")
        return
    st.session_state.pending_ctx = rag.retrieve(eff_question, live_schema=active_cat, mode=mode_code)
    q_norm = knowledge.normalized(eff_question)
    matched = next((s for s in scenarios_100.scenarios_100() if active_schema == "lab" and knowledge.normalized(s["question"]) == q_norm and s["reference_sql"]), None)
    if matched:
        st.session_state.pending_sql, st.session_state.last_chart = matched["reference_sql"], matched.get("chart", "bar")
        st.session_state.pending_gate = {"status": "DEMO_REFERENCE", "reason": "Ollama kapalı; referans SQL önizleniyor."}
        st.session_state.sql_editor_rev += 1
        query_hist.append_record(question=q, dataset=active_schema, schema=active_schema, model=active_model, status="DEMO_REFERENCE", sql=matched["reference_sql"], duration_ms=int((time.perf_counter() - t_start) * 1000), approval_status="onay_bekliyor")
    else:
        st.session_state.pending_sql = None
        st.session_state.pending_gate = {"status": "MODEL_UNAVAILABLE", "reason": "Aktif LLM (Ollama) kapalı; serbest soru için yerel model gerekir."}
        query_hist.append_record(question=q, dataset=active_schema, schema=active_schema, model=active_model, status="MODEL_UNAVAILABLE", duration_ms=int((time.perf_counter() - t_start) * 1000), approval_status="basarisiz", error_category="MODEL_UNAVAILABLE")
