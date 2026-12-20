"""5 canlı bug düzeltmesi ve modüler `core/` + `engine/` + `ui/` mimarisi doğrulama testleri."""

from __future__ import annotations

import ast
import json
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from core import errors as core_errors, models as core_models
from engine import validator
from sqldene import calisma_zamani as runtime, rag_motoru as rag, sonuc_zekasi as ri, sorgu_orkestratoru as ork
from sqldene.baglam_olusturucu import bicimlendirici, olusturucu as cb_olusturucu
from sqldene.soru_anlama import kural_kapisi

ROOT = Path(__file__).resolve().parent.parent


def test_sonuc_zekasi_np_int64_decimal_ve_lider_pay_yorumu() -> None:
    """np.int64 Türkçe biçimlenmeli, Decimal güvenle grafik seçmeli ve lider % pay/fark yazılmalıdır."""
    df_int = pd.DataFrame({
        "customer_name": ["Müşteri 06", "Müşteri 01", "Müşteri 03", "Müşteri 07"],
        "ciro": [21000, 16500, 16200, 15700],
    })
    assert ri.format_tr_number(df_int["ciro"].iloc[0]) == "21.000"
    intel = ri.analyze_results("2026-04 ilk 4 müşteri", df_int, schema_name="lab")
    joined = " ".join(intel["summary_lines"])
    assert "21.000" in joined
    assert "15.700" in joined
    assert "%30,26" in joined
    assert "4.500" in joined

    df_dec = pd.DataFrame({
        "customer_name": ["A", "B", "C"],
        "ciro": [Decimal("100.50"), Decimal("50.25"), Decimal("25.25")],
    })
    assert ri.recommend_chart(df_dec) == "bar"


def test_system_prompt_ascii_alias_kurali() -> None:
    """System prompt ASCII snake_case takma ad kuralını içermelidir."""
    bundle = cb_olusturucu.ContextBundle(
        question="Toplam ciro?",
        mode="E1",
        schema_name="lab",
        schema_section={"orders": {"columns": {"order_id": {"type": "INT"}}}},
    )
    bicimlendirici.assemble(bundle)
    assert "ASCII snake_case" in bundle.system_prompt
    assert "Türkçe karakter" in bundle.system_prompt


def test_turkce_alias_case_uyumu_ve_net_hata_mesaji() -> None:
    """AS TOPLAM_SATIŞ_ADESI ... ORDER BY toplam_satış_adesi çözülmeli; gerçek olmayan sütun reddedilmelidir."""
    cat = rag.catalog()
    ok_sql = (
        "SELECT p.product_name, SUM(oi.quantity) AS TOPLAM_SATIŞ_ADESI "
        "FROM lab.products p JOIN lab.order_items oi ON p.product_id = oi.product_id "
        "GROUP BY p.product_name ORDER BY toplam_satış_adesi DESC LIMIT 3"
    )
    assert validator.validate(ok_sql, catalog_data=cat)["valid"] is True

    bad_sql = (
        "SELECT p.product_name, SUM(oi.quantity) AS qty "
        "FROM lab.products p JOIN lab.order_items oi ON p.product_id = oi.product_id "
        "GROUP BY p.product_name ORDER BY toplam_satış_adesi DESC LIMIT 3"
    )
    res_bad = validator.validate(bad_sql, catalog_data=cat)
    assert res_bad["valid"] is False
    assert "ASCII snake_case" in res_bad["error"]


def test_orkestrator_bir_adimli_otomatik_onarim() -> None:
    """`otomatik_onar=True` iken InvalidSQLError sonrası 1 kez onarım denenip SQL_READY dönülebilmelidir."""
    cat = rag.catalog()
    bad_sql = "SELECT order_date FROM lab.order_items LIMIT 3;"
    good_sql = "SELECT order_date FROM lab.orders LIMIT 3;"
    with patch("engine.repair.ask_model", return_value=good_sql):
        with patch.object(runtime, "ask_model", return_value=bad_sql):
            haz = ork.sorgu_hazirla(
                "Son 3 sipariş tarihini göster.",
                catalog_data=cat,
                otomatik_onar=True,
                onay_gerekli=True,
            )
    assert haz["eski_durum"] == "ONAY_BEKLENIYOR" or haz["durum"] == "ONAY_BEKLENIYOR"
    assert "lab.orders" in haz["uretilen_sql"]


def test_turkish_synonyms_en_iyi_musteri_metric_kirli_kayit_yok() -> None:
    """`en iyi müşteri` hatalı metric kaydı temizlenmiş ve netleştirme kartı çalışıyor olmalıdır."""
    syns = json.loads((ROOT / "data" / "turkish_synonyms.json").read_text(encoding="utf-8"))
    bad = [s for s in syns if s.get("phrase") == "en iyi müşteri" and s.get("type") == "metric"]
    assert bad == []
    cat = rag.catalog()
    res = kural_kapisi.incele("En iyi müşteriler kimler?", katalog=cat)
    assert res["karar"] == "AMBIGUOUS"
    assert res["kategori"] == "metrik"


def test_tema_topolojik_fk_siralamasi_zinciri_korur() -> None:
    """`lab` şemasında FK zinciri topolojik sıralandığında tüm ilişkiler bitişik (dist=1) olur."""
    # streamlit olmadan tema.py içindeki _order_tables_topologically fonksiyonunu AST ile yükle
    tema_src = (ROOT / "arayuz" / "tema.py").read_text(encoding="utf-8")
    tree = ast.parse(tema_src)
    fn_node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_order_tables_topologically")
    ns: dict = {}
    exec(compile(ast.Module(body=[fn_node], type_ignores=[]), "tema_order", "exec"), ns)
    order_fn = ns["_order_tables_topologically"]

    tables = ["customers", "orders", "order_items", "products"]
    fks = [
        {"from_table": "orders", "to_table": "customers"},
        {"from_table": "order_items", "to_table": "orders"},
        {"from_table": "order_items", "to_table": "products"},
    ]
    ordered = order_fn(tables, fks, {"orders": 1, "order_items": 2})
    pos = {t: i for i, t in enumerate(ordered)}
    for fk in fks:
        assert abs(pos[fk["from_table"]] - pos[fk["to_table"]]) == 1, f"Ayrık kenar: {fk}, sıra: {ordered}"


def test_core_engine_ui_modul_boyut_sinirlari_ve_hiyerarsi() -> None:
    """Bölünen hiçbir modül 400 satırı aşmamalı; her sayfa <200 satır ve hata hiyerarşisi uyumlu olmalıdır."""
    assert issubclass(core_errors.InvalidSQLError, core_errors.ValidationError)
    assert issubclass(core_errors.QueryExecutionError, core_errors.ExecutionError)
    assert issubclass(core_errors.ModelUnavailableError, core_errors.LLMClientError)
    assert runtime.ValidatedSQL is core_models.ValidatedSQL

    for folder in ("core", "engine", "ui"):
        for py_file in (ROOT / folder).rglob("*.py"):
            line_count = len(py_file.read_text(encoding="utf-8").splitlines())
            assert line_count <= 400, f"{py_file} çok büyük: {line_count} satır"

    for page_file in (ROOT / "ui" / "pages").glob("p*.py"):
        line_count = len(page_file.read_text(encoding="utf-8").splitlines())
        assert line_count < 200, f"Sayfa 200 satır sınırını aştı: {page_file.name} ({line_count})"
