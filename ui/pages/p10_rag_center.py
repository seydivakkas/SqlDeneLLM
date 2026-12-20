"""10 · RAG Bilgi Merkezi sayfası."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from arayuz import tema as theme
from sqldene import calisma_zamani as runtime, rag_motoru as rag
from ui.state import active_dsn, page_header


def rag_center() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    active_cat = runtime.live_catalog(dsn=active_dsn(), schema=active_schema)
    sample_qs = rag.sample_questions_for_catalog(active_cat)
    if st.session_state.get("rag_question_schema") != active_schema:
        st.session_state.rag_question_schema = active_schema
        st.session_state.rag_question = sample_qs[0]
    page_header("10", "RAG Bilgi Merkezi (L3)", f"Aktif şema (`{active_schema}`) için 4 dinamik RAG bileşeni: Schema Linking, Hybrid Retrieval, FK Graph, Few-Shot.")
    q = st.text_input("Örnek Türkçe Soru", value=st.session_state.rag_question)
    st.session_state.rag_question = q
    q_cols = st.columns(min(3, len(sample_qs)))
    for i, sq in enumerate(sample_qs[:3]):
        if q_cols[i].button(f"Örnek {i+1}: {sq[:38]}...", key=f"rag_center_sample_{i}"):
            st.session_state.rag_question = sq
            st.rerun()

    val_matches = runtime.search_cell_values(q, active_cat, dsn=active_dsn())
    ctx = rag.retrieve(q, live_schema=active_cat, mode="E1", value_matches=val_matches)
    st.info(f"Şema: `{active_schema}` | RAG vektör motoru: `{ctx.get('rag_backend')}` | Seçilen tablolar: {', '.join(ctx['selected_tables'])}")

    t1, t2, t3, t4, t5 = st.tabs([
        "RAG-01 Schema Linking",
        "RAG-02 Hybrid Retrieval",
        "RAG-03 FK Graph",
        "RAG-04 Few-Shot",
        f"Hücre Değerleri ({len(val_matches)})",
    ])
    with t1:
        st.dataframe(pd.DataFrame(ctx["schema_links"]), width="stretch", hide_index=True)
    with t2:
        st.dataframe(pd.DataFrame(ctx["relevant_columns"]), width="stretch", hide_index=True)
    with t3:
        st.markdown(theme.fk_graph_svg(ctx["selected_tables"], catalog_data=active_cat), unsafe_allow_html=True)
        fk_list = active_cat.get("foreign_keys", [])
        if fk_list:
            st.dataframe(pd.DataFrame([
                {
                    "Kaynak": f"{fk['from_table']}.{fk['from_column']}",
                    "Hedef": f"{fk['to_table']}.{fk['to_column']}",
                    "Kaynak Türü": "Otomatik Sütun Çıkarımı (Inferred FK)" if fk.get("inferred") else "PostgreSQL Constraint",
                }
                for fk in fk_list
            ]), width="stretch", hide_index=True)
        st.write("JOIN Planı:", ctx["join_plan"])
        if ctx["join_ambiguities"]:
            st.warning(f"JOIN Belirsizliği: {ctx['join_ambiguities']}")
    with t4:
        for ex in ctx["few_shot_examples"]:
            origin = "Otomatik Şema Few-Shot" if ex.get("auto_generated") else "Kullanıcı Onaylı / Havuz"
            with st.expander(f"{ex['id']} · [{origin}] · {ex['question']}"):
                st.code(ex["sql"], language="sql")
    with t5:
        if val_matches:
            st.dataframe(pd.DataFrame(val_matches), width="stretch", hide_index=True)
        else:
            st.caption("Soru içinde veritabanı metin hücreleriyle doğrudan eşleşen özel değer bulunmadı.")
