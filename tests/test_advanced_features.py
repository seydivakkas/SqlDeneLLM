"""Gelişmiş özellik testleri: Router, Temporal, Rule Linter, Profiles, Feedback, mode=ro Sandbox ve Self-Healing."""

import sqlite3
from datetime import date
from pathlib import Path

from sqldene import feedback, profiles, rag, router, rule_linter, runtime, temporal


def test_hybrid_router_direct_vs_thinking() -> None:
    simple = router.route_query("Toplam ciro kaç TL?", selected_tables=["order_items"])
    assert simple["mode"] == "direct"
    assert simple["think"] is False

    complex_q = router.route_query(
        "Şehirlere göre aylık ciro trendini sırala.",
        selected_tables=["customers", "orders", "order_items"],
    )
    assert complex_q["mode"] == "thinking"
    assert complex_q["think"] is True


def test_temporal_relative_dates() -> None:
    ref = date(2026, 12, 3)
    h1 = temporal.resolve_temporal("Geçen ay toplam ciro ne kadardı?", ref_date=ref)
    assert any(h["start"] == "2026-11-01" and h["end"] == "2026-12-01" for h in h1)

    h2 = temporal.resolve_temporal("Son 3 ay içindeki satışlar", ref_date=ref)
    assert any(h["start"] == "2026-09-01" and h["end"] == "2027-01-01" for h in h2)

    h3 = temporal.resolve_temporal("Bu yıl toplam brüt kâr nedir?", ref_date=ref)
    assert any(h["start"] == "2026-01-01" and h["end"] == "2027-01-01" for h in h3)


def test_business_rule_linter_catches_missing_completed_and_limit() -> None:
    bad_sql = "SELECT c.city, SUM(oi.net_amount) FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.customers c ON c.customer_id = o.customer_id GROUP BY c.city;"
    warnings = rule_linter.lint_sql("Şehirlere göre en çok 3 ciro yapan ili göster", bad_sql, schema_name="lab")
    codes = {w["code"] for w in warnings}
    assert "MISSING_COMPLETED_FILTER" in codes
    assert "MISSING_LIMIT" in codes

    good_sql = "SELECT c.city, SUM(oi.net_amount) AS ciro FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.customers c ON c.customer_id = o.customer_id WHERE o.status = 'completed' GROUP BY c.city ORDER BY ciro DESC LIMIT 3;"
    assert rule_linter.lint_sql("Şehirlere göre en çok 3 ciro yapan ili göster", good_sql, schema_name="lab") == []


def test_sqlite_ro_sandbox_and_self_healing(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "test_ro.sqlite"
    conn = sqlite3.connect(str(db_path))
    runtime._populate_sqlite_db(conn, runtime.DEMO_FIXTURE)
    conn.close()

    # Yazma ve ATTACH ifadeleri kesin olarak reddedilmeli
    assert runtime.execute_sqlite_ro("DROP TABLE customers;", db_path)["status"] == "REJECTED"
    assert runtime.execute_sqlite_ro("ATTACH DATABASE ':memory:' AS extra;", db_path)["status"] == "REJECTED"
    assert runtime.execute_sqlite_ro("UPDATE customers SET city = 'X';", db_path)["status"] == "REJECTED"

    # Geçerli SELECT mode=ro ile çalışmalı
    ok_res = runtime.execute_sqlite_ro("SELECT COUNT(*) FROM customers;", db_path)
    assert ok_res["status"] == "ANSWERED"
    assert ok_res["rows"] == [[8]]

    # Self-healing OperationalError onarımı (<= 2 deneme)
    calls = {"n": 0}

    def fake_ask_model(prompt: str, **kwargs) -> str:
        calls["n"] += 1
        return "SELECT COUNT(*) AS cnt FROM customers;"

    monkeypatch.setattr(runtime, "ask_model", fake_ask_model)
    healed = runtime.execute_sqlite_self_heal(
        question="Kaç müşteri var?",
        sql="SELECT COUNT(*) FROM olmayan_tablo;",
        db_path=db_path,
        max_heal_attempts=2,
    )
    assert healed["status"] == "ANSWERED"
    assert healed["heal_attempts"] == 1
    assert healed["rows"] == [[8]]
    assert calls["n"] == 1


def test_schema_pruning_and_local_e5_backend() -> None:
    hybrid = rag.get_hybrid(force_demo=False)
    assert hybrid.backend == "e5_local"

    ctx = rag.retrieve("Müşteri şehirlerini listele", hybrid=hybrid, mode="E1")
    assert ctx["rag_backend"] == "e5_local"
    assert ctx["pruned_table_count"] >= 0
    for tinfo in ctx["schema"].values():
        for cinfo in tinfo["columns"].values():
            assert len(cinfo.get("samples", [])) <= 3


def test_profiles_and_feedback_loop(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(profiles, "PROFILES_DIR", tmp_path / "profiles")
    cat = {"schema": "test_hr", "tables": {"employees": {"description": "Çalışanlar", "columns": {"emp_id": {"type": "INTEGER"}}}}}
    prof = profiles.ensure_profile_from_catalog("test_hr", cat)
    assert "employees" in prof["table_descriptions"]

    profiles.add_profile_rule("test_hr", "Aktiflik", "Yalnız aktifler", must_contain="is_active")
    fb_file = tmp_path / "feedback.jsonl"
    fb = feedback.record_feedback(
        question="Aktif çalışan sayısı kaç?",
        sql="SELECT COUNT(*) FROM test_hr.employees WHERE is_active = True;",
        schema_name="test_hr",
        mode="E1",
        model="qwen3.5:4b",
        is_correct=True,
        promote_to_few_shot=True,
        feedback_path=fb_file,
    )
    assert fb["recorded"] is True
    assert fb["promoted"]["saved"] is True
    assert feedback.feedback_stats(fb_file)["correct"] == 1
