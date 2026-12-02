"""SqlDeneLLM / TRSQL Studio — Streamlit Uygulama Başlangıç Noktası."""

from __future__ import annotations

import streamlit as st

from sqldene import runtime
from sqldene.ingestion import loader
from ui import pages, theme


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

        schemas = loader.list_user_schemas()
        if st.session_state.active_schema not in schemas:
            schemas = [st.session_state.active_schema] + schemas
        st.selectbox("Aktif PostgreSQL Şeması", schemas, key="active_schema")

        models = runtime.list_ollama_models()
        if st.session_state.active_model not in models:
            models = [st.session_state.active_model] + models
        st.selectbox("Aktif LLM Modeli (Ollama)", models, key="active_model")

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
        st.caption(f"Şema: {st.session_state.active_schema}\nModel: {st.session_state.active_model}")

    services = runtime.check_services()
    theme.topbar(st.session_state.page, services, active_model=st.session_state.active_model)
    pages.PAGES[st.session_state.page]()


if __name__ == "__main__":
    main()
