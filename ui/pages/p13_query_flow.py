"""13 · Sorgu Akışı (L0–L9) sayfası."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from sqldene import calisma_zamani as runtime, rag_motoru as rag
from ui.state import active_dsn, page_header


def query_flow() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    active_cat = runtime.live_catalog(dsn=active_dsn(), schema=active_schema)
    page_header("13", "Sorgu Akışı (L0–L9)", f"Aktif şema (`{active_schema}`) katman bazlı işlem izi ve Context Builder 2.0 adımları.")
    ctx = st.session_state.pending_ctx or rag.retrieve(st.session_state.question, live_schema=active_cat, mode=st.session_state.mode)
    steps = [
        ("L0–L1", "Veri & PostgreSQL", f"Şema: {ctx['schema_name']} | Tablolar: {', '.join(ctx['selected_tables'])}"),
        ("L2–L3", "Türkçe NLP & RAG", f"Kavram: {len(ctx['schema_links'])} | Sütun: {len(ctx['relevant_columns'])} | Few-shot: {len(ctx['few_shot_examples'])}"),
        ("L4–L5", "İş Kuralları & Context Builder 2.0", f"Mod: {ctx['mode']} | Token: {ctx['token_report'].get('estimated_input_tokens')} / {ctx['token_report'].get('input_budget_tokens')}"),
        ("L6–L7", "Qwen3.5-4B & SQLGlot", st.session_state.last_sql or st.session_state.pending_sql or "Henüz SQL üretilmedi."),
        ("L8–L9", "Yürütme & Kanıt", f"Sonuç satırı: {st.session_state.last_result['row_count']}" if st.session_state.last_result else "Henüz çalıştırılmadı."),
    ]
    for code, title, detail in steps:
        with st.expander(f"{code} · {title}", expanded=True):
            st.write(detail)
    st.subheader("Context Builder 2.0 (CB01–CB12) İz Kayıtları")
    st.dataframe(pd.DataFrame(ctx["cb_trace"]), width="stretch", hide_index=True)
