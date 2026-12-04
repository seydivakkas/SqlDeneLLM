"""FAZ 14–15 regresyon testleri: Sonuç Zekâsı, Oturum İzolasyonu ve Bilimsel Benchmark."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pandas as pd

from arayuz import sayfalar as pages
from kiyaslama import rapor as report
from sqldene import rag_motoru as rag, sonuc_zekasi as result_intel


def test_sonuc_zekasi_id_haric_tutma_kirpma_demo_uyarisi_ve_pdf_kacis():
    """FAZ 14.1: ID sütunu KPI toplamına katılmaz, kırpma/demo uyarıları ve XML kaçışlı PDF üretilir."""
    df = pd.DataFrame({
        "customer_id": [1, 2, 3],
        "city": ["İstanbul", "Ankara", "İzmir"],
        "ciro": [1500.0, 900.0, 600.0],
    })
    res = result_intel.analyze_results(
        "Şehirlere göre ciro nedir?",
        df,
        sql="SELECT customer_id, city, ciro FROM lab.orders WHERE ciro < 5000 AND customer_id > 0;",
        schema_name="lab",
        truncated=True,
        row_limit=3,
        source="DEMO_FIXTURE_RO",
    )
    assert res["data_grounded"] is True
    assert res["truncated"] is True
    assert res["source"] == "DEMO_FIXTURE_RO"
    assert any("demo" in w.lower() for w in res["warnings"])
    assert any("en fazla 3" in w.lower() for w in res["warnings"])
    assert all("customer_id" not in k["label"].lower() for k in res["kpis"])
    assert any("ciro" in k["label"].lower() for k in res["kpis"])

    pdf_bytes = result_intel.export_pdf_report(
        "Ciro < 5000 & müşteri > 0?",
        df,
        "SELECT * FROM lab.orders WHERE ciro < 5000 AND customer_id > 0;",
        res,
        schema_name="lab",
    )
    assert pdf_bytes.startswith(b"%PDF")


def test_streamlit_oturum_izolasyonu_ve_turkce_durum_etiketleri():
    """FAZ 14.2: Şema/DSN değişimi tüm bekleyen + konuşma durumunu sıfırlar; model değişimi yalnızca bekleyen SQL'i temizler."""
    state = {
        "active_schema": "lab",
        "active_dsn": "",
        "active_model": "qwen3.5:4b",
        "pending_sql": "SELECT 1;",
        "pending_ctx": {"prompt": "p"},
        "pending_gate": {"status": "OK"},
        "pending_clarification": {"q": "?"},
        "last_result": {"rows": [[1]]},
        "last_sql": "SELECT 1;",
        "last_question": "Soru?",
        "sql_explanation": "Açıklama",
        "conversation_turns": [{"question": "Soru?", "sql": "SELECT 1;"}],
        "last_resolved_question": "Soru?",
    }
    init_res = pages.sync_session_isolation(state)
    assert init_res == {"scope_reset": False, "model_reset": False}

    # Model değişimi: bekleyen SQL temizlenir, konuşma geçmişi korunur
    state["active_model"] = "qwen2.5:7b"
    m_res = pages.sync_session_isolation(state)
    assert m_res == {"scope_reset": False, "model_reset": True}
    assert state["pending_sql"] is None
    assert state["pending_ctx"] is None
    assert len(state["conversation_turns"]) == 1

    # Şema değişimi: konuşma geçmişi ve son sonuç dahil her şey sıfırlanır
    state["pending_sql"] = "SELECT 2;"
    state["active_schema"] = "hr_demo"
    s_res = pages.sync_session_isolation(state)
    assert s_res == {"scope_reset": True, "model_reset": False}
    assert state["pending_sql"] is None
    assert state["last_result"] is None
    assert state["conversation_turns"] == []
    assert state["last_resolved_question"] == ""

    assert "CEVAPLANDI" in pages.turkce_durum_etiketi("ANSWERED")
    assert "REDDEDILDI" in pages.turkce_durum_etiketi("REJECTED")


def test_e0_kati_izolasyon_ve_benchmark_rapor_kirilimi(tmp_path: Path):
    """FAZ 15: E0 modunda RAG/KPI/kural/few-shot tamamen kapalıdır; benchmark raporu temiz/fallback bilgisini yazar."""
    ctx = rag.retrieve("2026-04 döneminde tamamlanan ciro nedir?", mode="E0")
    assert ctx["e0_isolated"] is True
    assert ctx["rag_backend"] == "disabled_e0"
    assert ctx["schema_links"] == []
    assert ctx["join_plan"] == []
    assert ctx["business_rules"] == []
    assert ctx["few_shot_examples"] == []
    assert ctx["semantic_kpis"] == []

    sample_payload = {
        "total_cases": 40,
        "distributions": 2,
        "modes": {
            "E0": {"passed": 10, "total": 40, "accuracy": 0.25, "clean_accuracy": 0.2174, "memo_fallback": False},
            "E1": {"passed": 30, "total": 40, "accuracy": 0.75, "clean_accuracy": 0.6957, "memo_fallback": False},
            "E2": {"passed": 30, "total": 40, "accuracy": 0.75, "clean_accuracy": 0.6957, "memo_fallback": True},
        },
    }
    paths = report.write_reports(sample_payload, tmp_path)
    md_text = paths["md"].read_text(encoding="utf-8")
    assert "Temiz (%)" in md_text
    assert "E2_MODUNDAN_E1_MODUNA_GECILDI" in md_text


def test_decimal_sutunlu_sonuc_dinamik_grafik_turleri_ve_kpi():
    """PostgreSQL NUMERIC/Decimal sütunları KPI ve tüm grafik türleri (bar/line/pie/scatter/table) için algılanmalıdır."""
    df = pd.DataFrame({
        "customer_name": ["Müşteri 06", "Müşteri 01", "Müşteri 03", "Müşteri 07"],
        "ciro": [Decimal("21000"), Decimal("16500"), Decimal("16200"), Decimal("15700")],
    })
    intel = result_intel.analyze_results("İlk 4 müşteri", df, schema_name="lab")
    assert intel["recommended_chart"] == "bar"
    assert len(intel["kpis"]) == 2
    assert intel["kpis"][0]["value"] == "69.400"

    assert result_intel.build_plotly_figure(df, chart_type="bar").data[0].type == "bar"
    assert result_intel.build_plotly_figure(df, chart_type="pie").data[0].type == "pie"
    line_fig = result_intel.build_plotly_figure(df, chart_type="line")
    assert line_fig.data[0].type == "scatter" and "lines" in (line_fig.data[0].mode or "")
    scatter_fig = result_intel.build_plotly_figure(df, chart_type="scatter")
    assert scatter_fig.data[0].type == "scatter" and scatter_fig.data[0].mode == "markers"
    assert result_intel.build_plotly_figure(df, chart_type="table") is None


def test_dinamik_er_diyagrami_ok_etiketleri_ve_veri_tipleri():
    """fk_graph_svg her veri setine özgü ok üstü etiketler (N:1 / BİLEŞİK) ve veri tipi etiketleri üretmelidir."""
    from arayuz import tema as theme

    cat = {
        "schema": "kurumsal_finans",
        "tables": {
            "butce": {
                "primary_keys": ["yil", "kalem_kod"],
                "columns": {"yil": {"type": "INTEGER"}, "kalem_kod": {"type": "TEXT"}, "tutar": {"type": "NUMERIC(14, 2)"}},
            },
            "harcama": {
                "primary_keys": ["harcama_id"],
                "columns": {"harcama_id": {"type": "INTEGER"}, "yil": {"type": "INTEGER"}, "kalem_kod": {"type": "TEXT"}, "tutar": {"type": "NUMERIC(14, 2)"}},
            },
            "birim": {
                "primary_keys": ["birim_id"],
                "columns": {"birim_id": {"type": "INTEGER"}, "ad": {"type": "TEXT"}},
            },
        },
        "foreign_keys": [
            {"from_table": "harcama", "from_column": "yil, kalem_kod", "to_table": "butce", "to_column": "yil, kalem_kod"},
            {"from_table": "harcama", "from_column": "birim_id", "to_table": "birim", "to_column": "birim_id"},
        ],
    }
    svg = theme.fk_graph_svg(["harcama", "butce"], catalog_data=cat)
    assert "Şema: kurumsal_finans · 3 tablo · 2 ilişki" in svg
    assert "birim_id (N:1)" in svg
    assert "BİLEŞİK (2)" in svg
    assert "NUM" in svg
    assert "INT" in svg
