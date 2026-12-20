"""RAG bağlam inceleme paneli ve canlı RAG telemetri kartları."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from arayuz import tema as theme
from ui.state import memo_used


def render_context_panel(ctx: dict[str, Any], key_prefix: str, catalog_data: dict[str, Any] | None = None) -> None:
    """Qwen'e giden tam prompt'u ve CB01–CB12 bağlam bileşenlerini gösterir."""
    del key_prefix
    tok = ctx.get("token_report", {})
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Mod", ctx.get("mode", "—"))
    m2.metric("Tablo", len(ctx.get("schema", {})))
    m3.metric("İş Kuralı", len(ctx.get("business_rules", [])))
    m4.metric("Token", f"{tok.get('estimated_input_tokens', '—')} / {tok.get('input_budget_tokens', '—')}")

    if ctx.get("mode") == "E2":
        if memo_used(ctx):
            st.success("MeMo deneysel bellek yanıtı bağlama eklendi.")
        else:
            st.warning("MeMo devre dışı / adapter bulunamadı; E2, deterministik iş kuralları ve RAG bağlamına geri düştü.")
    if ctx.get("conflicts"):
        st.warning(f"CB07 çelişki/uyarı: {ctx['conflicts']}")

    tabs = st.tabs(["Prompt", "Tablolar & JOIN", "🕸️ Bilgi Grafı", "İş Kuralları", "Few-Shot", "Kavram Eşleme", "CB01–CB12 İzi"])
    with tabs[0]:
        st.caption("Sistem mesajı")
        st.code(ctx.get("system_prompt", ""), language="text")
        st.caption("Kullanıcı mesajı (Qwen3.5-4B'ye giden tam metin)")
        st.code(ctx.get("prompt", ""), language="text")
    with tabs[1]:
        st.write("**Seçilen tablolar:**", ", ".join(ctx.get("selected_tables", [])) or "—")
        st.write("**Başlangıç (seed) tabloları:**", ", ".join(ctx.get("seed_tables", [])) or "—")
        st.markdown(theme.fk_graph_svg(ctx.get("selected_tables", []), catalog_data=catalog_data), unsafe_allow_html=True)
        st.write("**JOIN planı:**")
        if ctx.get("join_plan"):
            for j in ctx["join_plan"]:
                st.code(j, language="sql")
        else:
            st.caption("JOIN planı yok (E0 modu veya tek tablo).")
        cols = ctx.get("relevant_columns", [])
        if cols:
            st.write("**Hybrid Retrieval sütun skorları:**")
            cols_df = pd.DataFrame(cols)
            st.dataframe(
                cols_df[[c for c in ["table", "column", "bm25", "vector", "rrf"] if c in cols_df.columns]],
                width="stretch",
                hide_index=True,
            )
    with tabs[2]:
        gr = ctx.get("graph_rag") or {}
        if gr.get("enabled"):
            gc1, gc2, gc3 = st.columns(3)
            gc1.metric("Graf Düğümü", gr.get("node_count", 0))
            gc2.metric("Graf Kenarı", gr.get("edge_count", 0))
            gc3.metric("Yayılım Süresi", f"{gr.get('duration_ms', 0)} ms")
            if gr.get("top_nodes"):
                st.write("**Etkin Alt-Graf Düğüm Skorları (PPR):**")
                st.dataframe(pd.DataFrame(gr["top_nodes"]), width="stretch", hide_index=True)
            if gr.get("subgraph_edges"):
                st.write("**Etkin Alt-Graf Kenarları:**")
                st.dataframe(pd.DataFrame(gr["subgraph_edges"]), width="stretch", hide_index=True)
        else:
            st.caption("Bilgi Grafı bu modda devre dışı (E0 modu veya Graph RAG kapalı).")
    with tabs[3]:
        rules = ctx.get("business_rules", [])
        if rules:
            for r in rules:
                st.markdown(f"- {r}")
        else:
            st.caption("İş kuralı kullanılmadı (E0 modu).")
    with tabs[4]:
        shots = ctx.get("few_shot_examples", [])
        if shots:
            for ex in shots:
                st.markdown(f"**{ex.get('id', '')}** · {ex.get('question', '')}")
                st.code(ex.get("sql", ""), language="sql")
        else:
            st.caption("Few-shot örnek kullanılmadı (E0 modu).")
    with tabs[5]:
        links = ctx.get("schema_links", [])
        if links:
            st.dataframe(pd.DataFrame(links), width="stretch", hide_index=True)
        else:
            st.caption("Eşleşen Türkçe kavram yok.")
    with tabs[6]:
        st.dataframe(pd.DataFrame(ctx.get("cb_trace", [])), width="stretch", hide_index=True)


def render_live_rag_telemetry(ctx: dict[str, Any], mode_code: str) -> None:
    """4 RAG bileşeninin anlık işleyişini sayfanın üstünde canlı kartlar halinde gösterir."""
    if mode_code == "E0":
        st.caption("ℹ️ `E0` modunda gelişmiş RAG bileşenleri devre dışıdır (`E1` seçtiğinizde 4 RAG katmanı aktif işler).")
        return

    links = ctx.get("schema_links", [])
    rel_cols = ctx.get("relevant_columns", [])
    joins = ctx.get("join_plan", [])
    shots = ctx.get("few_shot_examples", [])
    backend = ctx.get("rag_backend", "e5_local")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        with st.container(border=True):
            st.markdown(theme.chip("RAG-01 · AKTİF", "ok"), unsafe_allow_html=True)
            st.markdown("**Schema Linking**")
            if links:
                phrases = ", ".join(f"`{lnk['phrase']}` ({lnk['match_mode']})" for lnk in links[:3])
                st.caption(f"{len(links)} kavram eşleşti: {phrases}")
            else:
                st.caption(f"Tablolar: {', '.join(ctx.get('selected_tables', [])) or '—'}")
    with c2:
        with st.container(border=True):
            badge = "e5_local + BM25 + RRF" if backend == "e5_local" else "Trigram + BM25 + RRF"
            st.markdown(theme.chip(f"RAG-02 · {badge}", "ok" if backend == "e5_local" else "warn"), unsafe_allow_html=True)
            st.markdown("**Hybrid Retrieval**")
            top_rrf = rel_cols[0]["rrf"] if rel_cols else 0
            st.caption(f"{len(rel_cols)} sütun sıralandı · En yüksek RRF: `{top_rrf}`")
    with c3:
        with st.container(border=True):
            st.markdown(theme.chip("RAG-03 · BFS AKTİF", "ok"), unsafe_allow_html=True)
            st.markdown("**Foreign Key Graph**")
            if joins:
                st.caption(f"{len(joins)} JOIN yolu: `{joins[0]}`" + (" ..." if len(joins) > 1 else ""))
            else:
                st.caption(f"Tek tablo / doğrudan erişim ({', '.join(ctx.get('selected_tables', []))})")
    with c4:
        with st.container(border=True):
            st.markdown(theme.chip("RAG-04 · AKTİF", "ok"), unsafe_allow_html=True)
            st.markdown("**Few-Shot Retrieval**")
            if shots:
                ids = ", ".join(f"`{s.get('id', '?')}`" for s in shots)
                st.caption(f"{len(shots)} benzer örnek seçildi: {ids}")
            else:
                st.caption("Bu şema için kayıtlı few-shot yok (⭐ ile ekleyebilirsiniz).")
