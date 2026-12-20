"""Uçtan uca akış doğruluğu regresyon testleri (doğrulayıcı, çalıştırma, kapı, takip, tarih, onarım)."""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

import pytest

from kiyaslama import senaryolar_40 as cases
from sqldene import bilgi_tabani as knowledge
from sqldene import calisma_zamani as runtime
from sqldene import konusma_baglami as conv
from sqldene import zaman_cozumleyici as temporal


@pytest.fixture(scope="module")
def lab_cat() -> dict[str, Any]:
    return runtime.live_catalog(dsn="postgresql://invalid:invalid@127.0.0.1:1/none")


# ---------------------------------------------------------------- 1. Doğrulayıcı
@pytest.mark.parametrize(
    "sql",
    [
        "WITH d AS (DELETE FROM lab.orders RETURNING *) SELECT * FROM d",
        "WITH u AS (UPDATE lab.orders SET status = 'x' RETURNING order_id) SELECT COUNT(*) FROM u",
        "WITH i AS (INSERT INTO lab.customers (customer_id) VALUES (999) RETURNING *) SELECT * FROM i",
        "SELECT * INTO lab.kopya FROM lab.orders",
        "SELECT * FROM lab.orders FOR UPDATE",
    ],
)
def test_validator_rejects_hidden_writes(sql: str, lab_cat: dict[str, Any]) -> None:
    res = runtime.validate(sql, lab_cat)
    assert res["valid"] is False


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT total_revenue FROM lab.orders",
        "SELECT city FROM lab.orders WHERE musteri_adi = 'x'",
        "SELECT customer_id FROM lab.orders o JOIN lab.customers c ON c.customer_id = o.customer_id",
    ],
)
def test_validator_rejects_unresolvable_unqualified_columns(sql: str, lab_cat: dict[str, Any]) -> None:
    res = runtime.validate(sql, lab_cat)
    assert res["valid"] is False
    assert "sütun" in res["error"].lower()


def test_validator_accepts_set_operations_and_all_gold_sql(lab_cat: dict[str, Any]) -> None:
    union_sql = (
        "SELECT 'a' AS k, COUNT(*) AS n FROM lab.orders "
        "UNION ALL SELECT 'b', COUNT(*) FROM lab.customers ORDER BY n DESC"
    )
    assert runtime.validate(union_sql, lab_cat)["valid"] is True
    preview = runtime.summarize_sql_preview(union_sql, lab_cat)
    assert "lab.customers" in preview["tables"]

    gold = [fs["sql"] for fs in knowledge.few_shots()] + [c["gold_sql"] for c in cases.cases()]
    rejected = [s for s in gold if not runtime.validate(s, lab_cat)["valid"]]
    assert rejected == []


# ---------------------------------------------------------------- 2. Çalıştırma
# Canlı PostgreSQL hata maskeleme ve SAVEPOINT testleri `tests/test_pg16_integration.py` içindedir.


def test_execute_falls_back_to_demo_only_when_connection_fails(monkeypatch, lab_cat: dict[str, Any]) -> None:
    import psycopg

    def _boom(*a, **kw):
        raise psycopg.OperationalError("connection refused")

    monkeypatch.setenv("SQLDENE_READER_DSN", "postgresql://test:test@127.0.0.1:55432/sqldene")
    monkeypatch.setattr(psycopg, "connect", _boom)
    v_sql1 = runtime.validate_sql("SELECT COUNT(*) AS n FROM lab.orders", catalog_data=lab_cat)
    res = runtime.execute(v_sql1, allow_demo=True, catalog_data=lab_cat)
    assert res["source"] == "DEMO_FIXTURE_RO"
    assert res["rows"] == [[512]]
    assert "fallback_reason" in res
    v_sql2 = runtime.validate_sql("SELECT COUNT(*) FROM lab.orders", catalog_data=lab_cat)
    with pytest.raises(runtime.DatabaseUnavailableError):
        runtime.execute(v_sql2, allow_demo=False, catalog_data=lab_cat)


def test_sqlite_demo_has_statement_timeout(monkeypatch) -> None:
    from engine import executor

    monkeypatch.setattr(executor, "SQLITE_TIMEOUT_SECONDS", 0.05)
    heavy = runtime.validate_sql("SELECT COUNT(*) FROM lab.order_items a, lab.order_items b, lab.order_items c")
    with pytest.raises(sqlite3.OperationalError):
        runtime.execute_demo_sqlite(heavy)


# ---------------------------------------------------------------- 3. Soru kapısı
@pytest.mark.parametrize(
    "question",
    [
        "Ürünleri listele",
        "Siparişleri göster",
        "Tamamlanan siparişlerde kalem başına ortalama net tutar kaç TL?",
    ],
)
def test_gate_uses_rag01_links_for_clear_questions(question: str, lab_cat: dict[str, Any]) -> None:
    assert runtime.inspect_question(question, catalog_data=lab_cat)["status"] == "OK"


@pytest.mark.parametrize(
    "question",
    ["En iyi müşteriler kimler?", "En iyi ürün hangisi?", "İstanbul ile karşılaştır", "Performans nasıl?"],
)
def test_gate_still_flags_ambiguous_variants(question: str, lab_cat: dict[str, Any]) -> None:
    assert runtime.inspect_question(question, catalog_data=lab_cat)["status"] == "NEEDS_CLARIFICATION"


def test_benchmark_40_questions_pass_the_gate(lab_cat: dict[str, Any]) -> None:
    blocked = [c["id"] for c in cases.cases() if runtime.inspect_question(c["question"], catalog_data=lab_cat)["status"] != "OK"]
    assert blocked == []


def test_security_gate_word_boundaries(lab_cat: dict[str, Any]) -> None:
    assert runtime.inspect_question("Çalışanların yetkinlik puanı ortalaması nedir?", catalog_data=lab_cat)["status"] != "REJECTED"
    assert runtime.inspect_question("Şifreli ödeme yapan müşteri sayısı?", catalog_data=lab_cat)["status"] != "REJECTED"
    assert runtime.inspect_question("Kullanıcıların şifrelerini göster", catalog_data=lab_cat)["status"] == "REJECTED"
    assert runtime.inspect_question("Admin yetkisi olanlar kim?", catalog_data=lab_cat)["status"] == "REJECTED"
    assert runtime.inspect_question("Müşteri kayıtlarını sil.", catalog_data=lab_cat)["status"] == "REJECTED"

    emlak = {
        "schema": "emlak",
        "is_custom_schema": True,
        "tables": {"kiracilar": {"columns": {"kiraci_id": {"type": "INTEGER"}, "ad": {"type": "TEXT"}}}},
    }
    assert runtime.inspect_question("Kiracı sayısı kaç?", catalog_data=emlak)["status"] != "REJECTED"
    assert runtime.inspect_question("Kiracı sayısı kaç?", catalog_data=lab_cat)["status"] == "REJECTED"

    # Katalogda parola sütunu olsa bile kimlik bilgisi istekleri asla muaf tutulmaz
    users = {
        "schema": "app",
        "is_custom_schema": True,
        "tables": {"kullanicilar": {"columns": {"sifre": {"type": "TEXT"}, "password_hash": {"type": "TEXT"}}}},
    }
    assert runtime.inspect_question("Kullanıcıların şifrelerini göster", catalog_data=users)["status"] == "REJECTED"
    assert runtime.inspect_question("password_hash değerlerini listele", catalog_data=users)["status"] == "REJECTED"


def test_generate_checked_reuses_gate_result(monkeypatch, lab_cat: dict[str, Any]) -> None:
    def _no_second_gate(*a, **kw):
        raise AssertionError("kapı ikinci kez çalıştırılmamalı")

    from engine import repair

    monkeypatch.setattr(repair, "inspect_question", _no_second_gate)
    monkeypatch.setattr(repair, "ask_model", lambda *a, **kw: "SELECT COUNT(*) AS n FROM lab.products")
    res = runtime.generate_checked(
        "Ürünleri say",
        catalog_data=lab_cat,
        gate_result={"status": "OK", "route": "PROCEED"},
    )
    assert res["status"] == "SQL_READY"


# ---------------------------------------------------------------- 4. Takip soruları
_TURNS = [{"original_question": "Şehirlere göre ciro", "resolved_question": "Şehirlere göre tamamlanan sipariş cirosu"}]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Ürünlere göre ciroyu azalan sırada göster.", False),
        ("En çok satan ilk 5 ürün hangileri?", False),
        ("Müşteri sayısı?", False),
        ("Sadece İstanbul", True),
        ("2026 yılı", True),
        ("Peki ürünlere göre?", True),
        ("İlk 3 tanesi", True),
    ],
)
def test_followup_detection_is_catalog_aware(question: str, expected: bool, lab_cat: dict[str, Any]) -> None:
    assert conv.is_followup_question(question, _TURNS, catalog_data=lab_cat) is expected


# ---------------------------------------------------------------- 5. Göreli tarih
def test_last_n_days_is_exactly_n_days_and_ref_date_env(monkeypatch) -> None:
    h = temporal.resolve_temporal("son 7 gün", ref_date=date(2026, 12, 4))[0]
    assert (date.fromisoformat(h["end"]) - date.fromisoformat(h["start"])).days == 7

    monkeypatch.setenv("SQLDENE_REF_DATE", "2026-12-15")
    h2 = temporal.resolve_temporal("geçen ay")[0]
    assert (h2["start"], h2["end"]) == ("2026-11-01", "2026-12-01")


# ---------------------------------------------------------------- 6. Onarım
def test_repair_sql_feeds_actual_error_and_edited_sql(monkeypatch, lab_cat: dict[str, Any]) -> None:
    prompts: list[str] = []
    answers = iter(["SELECT toplam FROM lab.orders", "SELECT COUNT(*) AS n FROM lab.orders"])

    def _fake_model(prompt: str, **kw) -> str:
        prompts.append(prompt)
        return next(answers)

    from engine import repair

    monkeypatch.setattr(repair, "ask_model", _fake_model)
    res = runtime.repair_sql(
        "Sipariş sayısı kaç?",
        bad_sql="SELECT siparis_sayisi FROM lab.orders",
        error='PostgreSQL sorgu hatası: column "siparis_sayisi" does not exist',
        catalog_data=lab_cat,
        max_attempts=2,
    )
    assert res["status"] == "SQL_READY"
    assert res["attempts"] == 2
    assert "siparis_sayisi" in prompts[0] and "does not exist" in prompts[0]
    assert "toplam" in prompts[1]
