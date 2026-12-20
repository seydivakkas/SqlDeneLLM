"""16 TRSQL Studio sayfasının kayıt sözlüğü (`PAGES`)."""

from __future__ import annotations

from typing import Callable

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

PAGES: dict[str, Callable[[], None]] = {
    "01 · Genel Bakış": overview,
    "02 · Veri Kaynakları": data_sources,
    "03 · Dosya Keşfi": file_discovery,
    "04 · Veri Önizleme": data_preview,
    "05 · Veri Temizleme": data_cleaning,
    "06 · Şema Eşleme": schema_mapping,
    "07 · Tablo İlişkileri": table_relations,
    "08 · PostgreSQL Veri Merkezi": postgres_hub,
    "09 · Knowledge Dataset Factory": knowledge_factory_page,
    "10 · RAG Bilgi Merkezi": rag_center,
    "11 · İş Kuralları ve Context Builder 2.0": memo_and_cb2,
    "12 · Türkçe Sorgu Laboratuvarı": query_lab,
    "13 · Sorgu Akışı (L0–L9)": query_flow,
    "14 · Analiz ve Raporlar": analysis_reports,
    "15 · Benchmark ve 100 Sorgu Test Lab": benchmark_lab,
    "16 · Sistem Durumu": system_status,
}

__all__ = ["PAGES"]
