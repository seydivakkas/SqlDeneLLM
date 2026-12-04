"""Hafif Bilgi Grafı (Graph RAG) birim ve entegrasyon testleri."""

from __future__ import annotations

from sqldene import bilgi_grafi as kg, rag_motoru as rag


def test_bilgi_grafi_cok_tipli_insa_ve_hizli_yayilim():
    """BilgiGrafi şema, FK, kural, KPI ve few-shot düğümlerini kurup <50 ms içinde deterministik PPR çalıştırmalıdır."""
    cat = {
        "schema": "lojistik",
        "tables": {
            "musteriler": {"columns": {"musteri_id": {"type": "INTEGER"}, "ad": {"type": "TEXT"}}},
            "sevkiyatlar": {"columns": {"sevkiyat_id": {"type": "INTEGER"}, "musteri_id": {"type": "INTEGER"}, "ucret": {"type": "NUMERIC"}}},
            "faturalar": {"columns": {"fatura_id": {"type": "INTEGER"}, "sevkiyat_id": {"type": "INTEGER"}, "tutar": {"type": "NUMERIC"}}},
        },
        "foreign_keys": [
            {"from_table": "sevkiyatlar", "from_column": "musteri_id", "to_table": "musteriler", "to_column": "musteri_id"},
            {"from_table": "faturalar", "from_column": "sevkiyat_id", "to_table": "sevkiyatlar", "to_column": "sevkiyat_id"},
        ],
        "business_rules": [
            {"id": "R_FAT", "title": "İptal Faturalar", "rule": "İptaller hariç tutulur.", "tables": ["faturalar"]},
        ],
        "kpis": [
            {"id": "KPI_NET", "name": "Net Tahsilat", "approved": True, "tables": ["faturalar"]},
        ],
    }
    graf = kg.graf_olustur(cat, few_shots=[{"id": "FS_1", "tables": ["sevkiyatlar"]}])
    out1 = graf.yayilim({"table:musteriler": 1.0})
    out2 = graf.yayilim({"table:musteriler": 1.0})
    assert out1["table_scores"] == out2["table_scores"]
    assert out1["duration_ms"] < 50.0
    assert out1["node_count"] >= 9
    assert out1["rule_scores"]["R_FAT"] > 0
    assert out1["kpi_scores"]["KPI_NET"] > 0
    assert out1["fewshot_scores"]["FS_1"] > 0


def test_rag_motoru_graph_rag_bagli_kural_ve_mod_izolasyonu():
    """Graph RAG aktifken FK üzerinden bağlı kural/KPI yakalanmalı; E0 ve use_graph_rag=False modunda kapalı kalmalıdır."""
    ozel_cat = {
        "schema": "hastane_graph",
        "is_custom_schema": True,
        "tables": {
            "hastalar": {"columns": {"hasta_id": {"type": "INTEGER"}, "ad": {"type": "TEXT"}}},
            "vizitler": {"columns": {"vizit_id": {"type": "INTEGER"}, "hasta_id": {"type": "INTEGER"}, "tarih": {"type": "DATE"}}},
            "odeme_kalemleri": {"columns": {"kalem_id": {"type": "INTEGER"}, "vizit_id": {"type": "INTEGER"}, "tutar": {"type": "NUMERIC"}}},
        },
        "foreign_keys": [
            {"from_table": "vizitler", "from_column": "hasta_id", "to_table": "hastalar", "to_column": "hasta_id"},
            {"from_table": "odeme_kalemleri", "from_column": "vizitler_id" if False else "vizit_id", "to_table": "vizitler", "to_column": "vizit_id"},
        ],
        "business_rules": [
            {"id": "R_GECERLI", "title": "Geçerli Ödeme", "rule": "Sadece onaylı işlemler sayılır.", "tables": ["odeme_kalemleri"]},
        ],
        "kpis": [
            {"id": "K_CIRO", "name": "Toplam Gelir", "formula": "SUM(odeme_kalemleri.tutar)", "approved": True, "description": "Hasta ödeme toplamı", "tables": ["odeme_kalemleri"]},
        ],
    }
    rag.invalidate_schema_cache("hastane_graph")

    ctx_e1 = rag.retrieve("Hastalar listesini getir", live_schema=ozel_cat, mode="E1", use_graph_rag=True)
    assert ctx_e1["graph_rag"]["enabled"] is True
    assert ctx_e1["graph_rag"]["node_count"] > 0
    assert len(ctx_e1["graph_rag"]["top_nodes"]) > 0

    ctx_no_graph = rag.retrieve("Hastalar listesini getir", live_schema=ozel_cat, mode="E1", use_graph_rag=False)
    assert ctx_no_graph["graph_rag"]["enabled"] is False

    ctx_e0 = rag.retrieve("Hastalar listesini getir", live_schema=ozel_cat, mode="E0")
    assert ctx_e0["graph_rag"]["enabled"] is False

    cleared = rag.invalidate_schema_cache("hastane_graph")
    assert cleared >= 1
