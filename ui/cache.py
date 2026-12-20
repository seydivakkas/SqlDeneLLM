"""Streamlit `@st.cache_resource` ve `@st.cache_data` önbellek katmanı."""

from __future__ import annotations

from typing import Any

import streamlit as st

from engine import db_pool
from sqldene import calisma_zamani as runtime, rag_motoru as rag, veri_setleri as datasets
from sqldene.veri_yukleme import yukleyici as loader
from sqldene.yapilandirma import ConfigurationError


@st.cache_resource(show_spinner=False)
def get_shared_hybrid() -> rag.Hybrid:
    """Paylaşımlı RAG Hybrid motorunu (yerel E5 / Trigram) oturumlar boyunca tek seferde başlatır."""
    return rag.get_hybrid()


@st.cache_resource(show_spinner=False)
def get_db_pool(dsn: str) -> Any:
    """Verilen DSN için paylaşımlı PostgreSQL `ConnectionPool` kaynağını tek seferde açar."""
    return db_pool.get_pool(dsn)


@st.cache_data(ttl=15, show_spinner=False)
def cached_check_services(dsn: str | None = None) -> dict[str, Any]:
    """PostgreSQL, Ollama ve yerel E5 erişilebilirlik kontrolünü kısa süreli önbellekler."""
    return runtime.check_services(dsn=dsn)


@st.cache_data(ttl=30, show_spinner=False)
def cached_ollama_models() -> list[str]:
    """Kurulu yerel Ollama model listesini önbellekler."""
    return runtime.list_ollama_models()


@st.cache_data(ttl=20, show_spinner=False)
def cached_datasets(dsn: str | None = None) -> list[dict[str, Any]]:
    """Kayıtlı veri seti listesini önbellekler (DSN tanımlı değilse demo `lab` döner)."""
    try:
        return datasets.list_datasets(dsn=dsn)
    except ConfigurationError:
        return [{"schema": "lab", "display_name": "lab (Demo)", "description": "Yerel demo şeması", "profile_ready": True, "memo_ready": False}]


@st.cache_data(ttl=20, show_spinner=False)
def cached_user_schemas(dsn: str | None = None) -> list[str]:
    """PostgreSQL kullanıcı şemaları listesini önbellekler."""
    try:
        return loader.list_user_schemas(dsn=dsn)
    except ConfigurationError:
        return ["lab"]


@st.cache_data(ttl=20, show_spinner=False)
def cached_live_catalog(dsn: str | None = None, schema: str = "lab") -> dict[str, Any]:
    """Aktif şema kataloğunu kısa TTL ile önbellekler."""
    return runtime.live_catalog(dsn=dsn, schema=schema)


def clear_ui_caches() -> None:
    """Şema veya DSN değiştiğinde salt-okunur Streamlit veri önbelleklerini temizler."""
    cached_check_services.clear()
    cached_datasets.clear()
    cached_user_schemas.clear()
    cached_live_catalog.clear()
