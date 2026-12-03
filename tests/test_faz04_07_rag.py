"""FAZ 04-07 regresyon testleri: şema kimliği, E5/demo ayrımı, KPI-JOIN tutarlılığı, sızıntı ve few-shot yaşam döngüsü."""

from __future__ import annotations

from pathlib import Path

from kiyaslama import senaryolar_40
from sqldene import bilgi_tabani as knowledge
from sqldene import geri_bildirim as feedback
from sqldene import profiller as profiles
from sqldene import rag_motoru as rag
from sqldene import sizinti_analizi


def test_sema_kimligi_ve_sinirli_onbellek() -> None:
    cat_a = {"schema": "ortak", "tables": {"tablo": {"columns": {"id": {"type": "INTEGER"}}}}}
    cat_b = {"schema": "ortak", "tables": {"tablo": {"columns": {"id": {"type": "INTEGER"}, "tutar": {"type": "NUMERIC"}}}}}
    id_a = rag.sema_kimligi_uret(cat_a, connection_id="PG-1")
    id_b = rag.sema_kimligi_uret(cat_b, connection_id="PG-1")
    id_c = rag.sema_kimligi_uret(cat_a, connection_id="PG-2")
    assert id_a != id_b
    assert id_a != id_c

    h = rag.Hybrid(force_demo=True)
    for i in range(rag.MAX_CACHE_SIZE + 25):
        h._cached(f"metin_{i}", namespace=id_a)
    assert len(h._cache) <= rag.MAX_CACHE_SIZE

    silinen = h.clear_namespace("ortak")
    assert silinen == len(h._cache) or silinen > 0


def test_e5_ve_trigram_demo_ayrimi() -> None:
    demo_engine = rag.Hybrid(force_demo=True)
    ctx = rag.retrieve("Müşteri sayısını göster.", hybrid=demo_engine)
    assert ctx["rag_backend"] == "trigram_demo"
    assert ctx["gercek_e5_mi"] is False
    assert "trigram demo" in ctx["e5_uyari"].lower()


def test_kpi_eklenen_tablo_join_planina_dahil_edilir() -> None:
    cat = {
        "schema": "okul",
        "is_custom_schema": True,
        "tables": {
            "ogrenciler": {"primary_keys": ["ogr_id"], "columns": {"ogr_id": {"type": "INTEGER"}, "ad": {"type": "TEXT"}}},
            "notlar": {"primary_keys": ["not_id"], "columns": {"not_id": {"type": "INTEGER"}, "ogr_id": {"type": "INTEGER"}, "puan": {"type": "NUMERIC"}}},
        },
        "foreign_keys": [
            {"from_table": "notlar", "from_column": "ogr_id", "to_table": "ogrenciler", "to_column": "ogr_id"}
        ],
        "kpis": [
            {
                "id": "KPI01",
                "name": "Başarı Endeksi",
                "synonyms": ["basari endeksi"],
                "description": "Öğrenci not ortalaması",
                "formula": "AVG(notlar.puan)",
                "tables": ["notlar"],
                "columns": ["notlar.puan"],
                "approved": True,
            }
        ],
        "business_rules": [],
        "few_shots": [],
    }
    ctx = rag.retrieve("Öğrencilerin başarı endeksi nedir?", live_schema=cat, hybrid=rag.Hybrid(force_demo=True))
    assert "notlar" in ctx["selected_tables"]
    assert any("notlar" in j and "ogrenciler" in j for j in ctx["join_plan"])


def test_sql_ast_sizinti_analizi_ve_40_soru_olcumu() -> None:
    fp1 = sizinti_analizi.sql_sablon_parmak_izi("SELECT city, COUNT(*) FROM lab.customers WHERE city = 'İstanbul' GROUP BY city;")
    fp2 = sizinti_analizi.sql_sablon_parmak_izi("SELECT c.city, COUNT(*) FROM lab.customers c WHERE c.city = 'Ankara' GROUP BY c.city;")
    assert fp1 == fp2

    rep = sizinti_analizi.benchmark_sizinti_raporu(senaryolar_40.cases(), knowledge.few_shots())
    assert rep["toplam_benchmark"] == 40
    assert len(rep["birebir_soru"]) == 8
    assert len(rep["sablon_ortusmesi"]) == 17
    assert len(rep["temiz_sorular"]) == 23


def test_feedback_onerildi_yasam_dongusu_ve_benchmark_korumasi(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(profiles, "PROFILES_DIR", tmp_path / "profiles")
    fb_file = tmp_path / "feedback.jsonl"
    before_fs = len(knowledge.few_shots())

    fb = feedback.record_feedback(
        question="Bölge bazlı net satış tutarı nedir?",
        sql="SELECT c.city, SUM(oi.net_amount) FROM lab.orders o JOIN lab.customers c ON c.customer_id = o.customer_id JOIN lab.order_items oi ON oi.order_id = o.order_id GROUP BY c.city;",
        schema_name="ozel_satis",
        mode="E1",
        model="qwen3.5:4b",
        is_correct=True,
        promote_to_few_shot=True,
        tables=["orders", "customers", "order_items"],
        feedback_path=fb_file,
    )
    assert fb["recorded"] is True
    assert fb["promoted"]["lifecycle_status"] == "ONERILDI"
    # Git'teki data/few_shot.jsonl dosyası değişmemeli
    assert len(knowledge.few_shots()) == before_fs

    cat = {
        "schema": "ozel_satis",
        "is_custom_schema": True,
        "tables": {
            "orders": {"primary_keys": ["order_id"], "columns": {"order_id": {"type": "INTEGER"}, "customer_id": {"type": "INTEGER"}}},
            "customers": {"primary_keys": ["customer_id"], "columns": {"customer_id": {"type": "INTEGER"}, "city": {"type": "TEXT"}}},
            "order_items": {"primary_keys": ["item_id"], "columns": {"item_id": {"type": "INTEGER"}, "order_id": {"type": "INTEGER"}, "net_amount": {"type": "NUMERIC"}}},
        },
        "foreign_keys": [],
    }
    # ONERILDI aşamasındaki örnek RAG-04 seçimine girmemeli
    ctx_pending = rag.retrieve("İl bazlı net satış nedir?", live_schema=cat, hybrid=rag.Hybrid(force_demo=True))
    assert not any(fs.get("id") == fb["promoted"]["record"]["id"] for fs in ctx_pending["few_shot_examples"])

    # AKTIF aşamasına geçirildiğinde RAG-04 havuzuna katılmalı
    adv = profiles.advance_few_shot_status("ozel_satis", fb["promoted"]["record"]["id"], "AKTIF")
    assert adv["updated"] is True
    ctx_active = rag.retrieve("İl bazlı net satış nedir?", live_schema=cat, hybrid=rag.Hybrid(force_demo=True))
    assert any(fs.get("id") == fb["promoted"]["record"]["id"] for fs in ctx_active["few_shot_examples"])
