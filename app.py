"""SqlDeneLLM Streamlit entry point."""
import streamlit as st
from ui.pages import PAGES

st.set_page_config(page_title="SqlDeneLLM | Laboratuvar", page_icon="🧪", layout="wide")
st.sidebar.title("SqlDeneLLM")
st.sidebar.caption("Türkçe Text-to-SQL • Yerel deney laboratuvarı")
page=st.sidebar.radio("Sayfalar",list(PAGES),key="nav")
st.sidebar.divider()
st.sidebar.caption("PostgreSQL • Qwen3.5-2B • Hybrid RAG • MeMo")
st.sidebar.markdown("[GitHub Actions](https://github.com/seydivakkas/SqlDeneLLM/actions)")
st.title(page)
st.caption("PostgreSQL verileri bilir, RAG veritabanını tanır, MeMo iş kurallarını öğrenir, Qwen SQL üretir.")
try:
    PAGES[page]()
except Exception as exc:
    st.error(f"İşlem tamamlanamadı: {exc}")
