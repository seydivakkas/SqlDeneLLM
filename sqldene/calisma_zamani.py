"""Geriye dönük uyumlu ince re-export cephesi (gerçek modüller: `core/*` ve `engine/*`)."""

from __future__ import annotations

from core.errors import (
    ContextValidationError,
    DatabaseUnavailableError,
    InvalidSQLError,
    ModelUnavailableError,
    QueryExecutionError,
)
from core.models import ValidatedSQL, assert_validated_sql as _assert_validated_sql
from engine.catalog import (
    build_cross_schema_catalog,
    check_services,
    live_catalog,
    search_cell_values,
)
from engine.demo_fixture import DEMO_FIXTURE, build_demo_fixture as _build_demo_fixture
from engine.executor import (
    SQLITE_TIMEOUT_SECONDS,
    _install_sqlite_timeout,
    _populate_sqlite_db,
    _sqlite_ro_authorizer,
    _to_sqlite_sql,
    execute,
    execute_demo_sqlite,
    execute_sqlite_ro,
    execute_sqlite_self_heal,
    explain_cost_check,
)
from engine.llm_client import (
    DEFAULT_MODEL,
    DEFAULT_OLLAMA_URL,
    SECURITY_PATTERNS as _SECURITY_PATTERNS,
    ask_model,
    extract_sql as _extract_sql,
    gate_signature as _gate_signature,
    inspect_question,
    list_ollama_models,
    term_in_catalog as _term_in_catalog,
)
from engine.repair import generate, generate_checked, repair_sql
from engine.sql_text import (
    build_create_table_ddl as _build_create_table_ddl,
    explain_sql_tr,
    format_sql,
    summarize_sql_preview,
)
from engine.validator import (
    ALLOWED_PG_FUNCTIONS,
    DANGEROUS_FUNC_PREFIXES as _DANGEROUS_FUNC_PREFIXES,
    FORBIDDEN_FUNCTIONS,
    FORBIDDEN_NODE_TYPES as _FORBIDDEN_NODE_TYPES,
    FORBIDDEN_SCHEMAS,
    normalize_pg_dialect,
    validate,
    validate_sql,
)

__all__ = [
    "ALLOWED_PG_FUNCTIONS",
    "ContextValidationError",
    "DEFAULT_MODEL",
    "DEFAULT_OLLAMA_URL",
    "DEMO_FIXTURE",
    "DatabaseUnavailableError",
    "FORBIDDEN_FUNCTIONS",
    "FORBIDDEN_SCHEMAS",
    "InvalidSQLError",
    "ModelUnavailableError",
    "QueryExecutionError",
    "SQLITE_TIMEOUT_SECONDS",
    "ValidatedSQL",
    "ask_model",
    "build_cross_schema_catalog",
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
