"""Geriye dönük uyumlu ince re-export cephesi (gerçek modüller: `ui/*`)."""

from __future__ import annotations

from ui.components.comparison import (
    MODE_LABELS,
    render_comparison as _render_comparison,
    run_comparison as _run_comparison,
    run_model_ab as _run_model_ab,
)
from ui.components.rag_panel import (
    render_context_panel as _render_context_panel,
    render_live_rag_telemetry as _render_live_rag_telemetry,
)
from ui.components.sql_approval import heal_pending_sql as _heal_pending_sql
from ui.pages import PAGES
from ui.pages.p01_overview import overview
from ui.pages.p02_data_sources import data_sources
from ui.pages.p03_file_discovery import file_discovery
from ui.pages.p04_data_preview import data_preview
from ui.pages.p05_data_cleaning import data_cleaning
from ui.pages.p06_schema_mapping import schema_mapping
from ui.pages.p07_table_relations import table_relations
from ui.pages.p08_postgres_hub import postgres_hub
from ui.pages.p09_knowledge_factory import knowledge_factory_page
from ui.pages.p10_rag_center import rag_center
from ui.pages.p11_rules_cb2 import memo_and_cb2
from ui.pages.p12_query_lab import query_lab
from ui.pages.p13_query_flow import query_flow
from ui.pages.p14_reports import analysis_reports
from ui.pages.p15_benchmark import benchmark_lab
from ui.pages.p16_status import system_status
from ui.state import (
    PAGE_GROUPS,
    active_dsn as _active_dsn,
    active_modes as _active_modes,
    go as _go,
    hazirlik_to_ui as _hazirlik_to_ui,
    init_state,
    memo_used as _memo_used,
    page_header as _page_header,
    progress_count as _progress_count,
    push_history as _push_history,
    sync_session_isolation,
    turkce_durum_etiketi,
)

__all__ = [
    "MODE_LABELS",
    "PAGES",
    "PAGE_GROUPS",
    "analysis_reports",
    "benchmark_lab",
    "data_cleaning",
    "data_preview",
    "data_sources",
    "file_discovery",
    "init_state",
    "knowledge_factory_page",
    "memo_and_cb2",
    "overview",
    "postgres_hub",
    "query_flow",
    "query_lab",
    "rag_center",
    "schema_mapping",
    "sync_session_isolation",
    "system_status",
    "table_relations",
    "turkce_durum_etiketi",
]
