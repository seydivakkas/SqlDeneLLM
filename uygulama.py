"""SqlDeneLLM / TRSQL Studio — Streamlit Uygulama Başlangıç Noktası."""

from __future__ import annotations

import streamlit as st

from arayuz import sayfalar as pages, tema as theme
from ui import cache as ui_cache


def main() -> None:
    """Streamlit uygulamasını başlatır, sol menüyü çizer ve seçili sayfayı çalıştırır."""
    st.set_page_config(
        page_title="TRSQL Studio | SqlDeneLLM v3",
        page_icon="🗄️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    theme.inject_css()
    pages.init_state()

    if st.session_state.get("pending_page"):
        st.session_state.page = st.session_state.pop("pending_page")
    if st.session_state.get("pending_schema"):
        st.session_state.active_schema = st.session_state.pop("pending_schema")

    with st.sidebar:
        st.markdown("### 🗄️ TRSQL Studio")
        st.caption("SqlDeneLLM v3 · Tamamen Yerel")

        with st.expander("🔌 PostgreSQL Bağlantısı (DSN)", expanded=False):
            dsn_input = st.text_input(
                "Bağlantı Adresi (DSN)",
                value=st.session_state.get("active_dsn", ""),
                placeholder="postgresql://user:pass@host:5432/db",
                key="sidebar_dsn_input",
            )
            bc1, bc2 = st.columns(2)
            if bc1.button("Bağlan", key="sidebar_dsn_apply", width="stretch"):
                st.session_state.active_dsn = dsn_input.strip()
                st.session_state.pending_sql = None
                st.session_state.pending_ctx = None
                ui_cache.clear_ui_caches()
                st.rerun()
            if bc2.button("Yerel", key="sidebar_dsn_reset", width="stretch"):
                st.session_state.active_dsn = ""
                st.session_state.pending_schema = "lab"
                st.session_state.pending_sql = None
                st.session_state.pending_ctx = None
                ui_cache.clear_ui_caches()
                st.rerun()

        active_dsn = st.session_state.get("active_dsn", "").strip() or None
        ds_list = ui_cache.cached_datasets(dsn=active_dsn)
        schemas = [d["schema"] for d in ds_list] or ui_cache.cached_user_schemas(dsn=active_dsn)
        ds_labels = {d["schema"]: d["display_name"] for d in ds_list}
        if st.session_state.active_schema not in schemas:
            if active_dsn:
                st.session_state.active_schema = schemas[0]
            else:
                schemas = [st.session_state.active_schema] + schemas
        st.selectbox(
            "Aktif Veri Seti / Şema",
            schemas,
            format_func=lambda s: ds_labels.get(s, s),
            key="active_schema",
        )

        models = ui_cache.cached_ollama_models()
        if st.session_state.active_model not in models:
            models = [st.session_state.active_model] + models
        st.selectbox("Aktif LLM Modeli (Ollama)", models, key="active_model")
        pages.sync_session_isolation(st.session_state)

        all_labels = [p for _, plist in pages.PAGE_GROUPS for p in plist]
        if st.session_state.page not in all_labels:
            st.session_state.page = all_labels[0]
        st.radio(
            "Menü",
            all_labels,
            key="page",
            label_visibility="collapsed",
        )
        st.divider()
        conn_label = "Dış PostgreSQL" if active_dsn else "Yerel Docker PG"
        st.caption(f"Bağlantı: {conn_label}\nŞema: {st.session_state.active_schema}\nModel: {st.session_state.active_model}")

    services = ui_cache.cached_check_services(dsn=active_dsn)
    theme.topbar(st.session_state.page, services, active_model=st.session_state.active_model)
    pages.PAGES[st.session_state.page]()


if __name__ == "__main__":
    main()
