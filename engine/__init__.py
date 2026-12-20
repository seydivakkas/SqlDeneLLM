"""TRSQL Studio çalışma motoru: katalog, doğrulama, LLM istemcisi, onarım ve yürütme."""

from engine.catalog import build_cross_schema_catalog, check_services, live_catalog, search_cell_values
from engine.demo_fixture import DEMO_FIXTURE, build_demo_fixture
from engine.executor import (
    execute,
    execute_demo_sqlite,
    execute_sqlite_ro,
    execute_sqlite_self_heal,
    explain_cost_check,
)
from engine.llm_client import (
    DEFAULT_MODEL,
    DEFAULT_OLLAMA_URL,
    ask_model,
    inspect_question,
    list_ollama_models,
)
from engine.repair import generate, generate_checked, repair_sql
from engine.sql_text import explain_sql_tr, format_sql, summarize_sql_preview
from engine.validator import normalize_pg_dialect, validate, validate_sql

__all__ = [
    "DEFAULT_MODEL",
    "DEFAULT_OLLAMA_URL",
    "DEMO_FIXTURE",
    "ask_model",
    "build_cross_schema_catalog",
    "build_demo_fixture",
    "check_services",
    "execute",
    "execute_demo_sqlite",
    "execute_sqlite_ro",
    "execute_sqlite_self_heal",
    "explain_cost_check",
    "explain_sql_tr",
    "format_sql",
    "generate",
    "generate_checked",
    "inspect_question",
    "list_ollama_models",
    "live_catalog",
    "normalize_pg_dialect",
    "repair_sql",
    "search_cell_values",
    "summarize_sql_preview",
    "validate",
    "validate_sql",
]
