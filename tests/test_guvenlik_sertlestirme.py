"""Güvenlik sertleştirme testleri: Hardcoded DSN, Pydantic v2 sözleşmeleri ve ValidatedSQL/EXPLAIN."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from sqldene import calisma_zamani as runtime
from sqldene.baglam_olusturucu import bicimlendirici as formatter, olusturucu as builder
from sqldene.baglam_olusturucu.modeller import BusinessRuleSpec, KpiSpec
from sqldene.veri_yukleme import yukleyici as loader
from sqldene.yapilandirma import ConfigurationError, get_admin_dsn, get_reader_dsn


def test_eksik_dsn_sessizce_varsayilan_sifreye_dusmez(monkeypatch: pytest.MonkeyPatch) -> None:
    """SQLDENE_READER_DSN ve SQLDENE_ADMIN_DSN yoksa ConfigurationError fırlatılmalıdır."""
    monkeypatch.delenv("SQLDENE_READER_DSN", raising=False)
    monkeypatch.delenv("SQLDENE_ADMIN_DSN", raising=False)
    monkeypatch.delenv("SQLDENE_DSN", raising=False)

    with pytest.raises(ConfigurationError, match="SQLDENE_READER_DSN"):
        get_reader_dsn()
    with pytest.raises(ConfigurationError, match="SQLDENE_ADMIN_DSN"):
        get_admin_dsn()

    v_sql = runtime.validate_sql("SELECT COUNT(*) FROM lab.customers;")
    with pytest.raises(ConfigurationError):
        runtime.execute(v_sql, allow_demo=True)
    with pytest.raises(ConfigurationError):
        runtime.explain_cost_check(v_sql)
    with pytest.raises(ConfigurationError):
        loader.list_user_schemas()
    with pytest.raises(ConfigurationError):
        loader.check_schema_integrity("lab")
    with pytest.raises(ConfigurationError):
        loader.sync_demo_fixture_to_postgres()

    # Ortam değişkeni tanımlıysa doğrudan onu döndürmelidir
    monkeypatch.setenv("SQLDENE_READER_DSN", "postgresql://r_user:r_pass@localhost:55432/db")
    monkeypatch.setenv("SQLDENE_ADMIN_DSN", "postgresql://a_user:a_pass@localhost:55432/db")
    assert get_reader_dsn() == "postgresql://r_user:r_pass@localhost:55432/db"
    assert get_admin_dsn() == "postgresql://a_user:a_pass@localhost:55432/db"


def test_repoda_hardcoded_sifre_kalmadi() -> None:
    """Kod ve yapılandırma dosyalarında eski sabit şifreler bulunmamalıdır."""
    forbidden = ("sqldene_dev_password", "sqldene_readonly_pass")
    targets = [
        Path("sqldene/calisma_zamani.py"),
        Path("sqldene/veri_yukleme/yukleyici.py"),
        Path("sqldene/veri_setleri.py"),
        Path("sqldene/sorgu_orkestratoru.py"),
        Path("kiyaslama/calistir.py"),
        Path("compose.yaml"),
        Path("veritabani/baslangic.sql"),
        Path(".env.example"),
    ]
    for path in targets:
        text = path.read_text(encoding="utf-8")
        for secret in forbidden:
            assert secret not in text, f"Sabit şifre tespit edildi: {path} -> {secret}"


def test_pydantic_kpi_eksik_formula_ve_zorunlu_alan_sozlesmesi() -> None:
    """Eksik formula içeren KPI çökmeden işlenmeli; zorunlu alan eksikse ValidationError verilmelidir."""
    kpi_no_formula = KpiSpec(name="Toplam Gelir", description="Onaylı ödeme toplamı")
    assert kpi_no_formula.formula is None
    with pytest.raises(ValidationError):
        kpi_no_formula.name = "Degistirilemez"  # type: ignore[misc]

    with pytest.raises(ValidationError):
        KpiSpec(name="")
    with pytest.raises(ValidationError):
        BusinessRuleSpec(id="R_EKSIK")  # type: ignore[call-arg]

    bundle = builder.ContextBundle(
        question="Toplam gelir nedir?",
        mode="E1",
        schema_name="hastane",
        catalog_data={
            "schema": "hastane",
            "tables": {
                "odemeler": {
                    "columns": {"odeme_id": {"type": "INTEGER"}, "tutar": {"type": "NUMERIC"}},
                }
            },
        },
        selected_tables=["odemeler"],
        semantic_kpis=[
            {"id": "K_NO_FORMULA", "name": "Toplam Gelir", "approved": True, "description": "Ödeme toplamı"}
        ],
        business_rules=[{"id": "R1", "rule": "İptal kayıtlar hariç tutulur."}],
    )
    cfg = builder.ContextConfig()
    bundle = formatter.build_schema(bundle, cfg)
    bundle = formatter.prepare_rules(bundle, cfg)
    bundle = formatter.assemble(bundle)
    assert "Toplam Gelir" in bundle.user_prompt
    assert "Ödeme toplamı" in bundle.user_prompt
    assert "Formül=`None`" not in bundle.user_prompt


def test_validated_sql_zorunlulugu_ve_explain_ast_reddi(tmp_path: Path) -> None:
    """Ham SQL string'i EXPLAIN/yürütme tarafından reddedilmeli; çoklu/yan etkili SQL AST'de engellenmelidir."""
    # Doğrudan constructor engeli
    with pytest.raises(TypeError, match="validate_sql"):
        runtime.ValidatedSQL("SELECT 1", "postgres", 1, object())

    # Ham string EXPLAIN ve yürütme fonksiyonlarına verilemez
    with pytest.raises(runtime.InvalidSQLError):
        runtime.explain_cost_check("SELECT 1;")  # type: ignore[arg-type]
    with pytest.raises(runtime.InvalidSQLError):
        runtime.execute("SELECT COUNT(*) FROM lab.customers;")  # type: ignore[arg-type]
    with pytest.raises(runtime.InvalidSQLError):
        runtime.execute_demo_sqlite("SELECT COUNT(*) FROM lab.customers;")  # type: ignore[arg-type]
    with pytest.raises(runtime.InvalidSQLError):
        runtime.execute_sqlite_ro("SELECT 1;", tmp_path / "bos.sqlite")  # type: ignore[arg-type]

    # Çoklu ifade (stacked query) ve yan etkili SQL EXPLAIN öncesinde AST düzeyinde reddedilir
    for bad_sql in (
        "SELECT COUNT(*) FROM lab.orders; DROP TABLE lab.orders;",
        "SELECT 1; SELECT pg_sleep(5);",
        "WITH d AS (DELETE FROM lab.orders RETURNING *) SELECT * FROM d",
        "UPDATE lab.orders SET status = 'cancelled';",
    ):
        with pytest.raises(runtime.InvalidSQLError):
            runtime.validate_sql(bad_sql)

    # Geçerli ValidatedSQL yalnızca validate_sql() ile üretilebilir ve str() ile SQL metnini korur
    v_ok = runtime.validate_sql("SELECT COUNT(*) FROM lab.customers;")
    assert isinstance(v_ok, runtime.ValidatedSQL)
    assert v_ok.dialect == "postgres"
    assert v_ok.statement_count == 1
    assert str(v_ok) == "SELECT COUNT(*) FROM lab.customers;"
