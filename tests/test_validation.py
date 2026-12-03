"""SQL izin, güvenlik, belirsizlik ve CTE doğrulama testleri."""

from pathlib import Path

from sqldene import bilgi_tabani as knowledge, calisma_zamani as runtime


def test_validate_allows_valid_select_and_cte() -> None:
    sql1 = "SELECT c.city, SUM(oi.net_amount) AS ciro FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.customers c ON c.customer_id = o.customer_id WHERE o.status = 'completed' GROUP BY c.city;"
    assert runtime.validate(sql1)["valid"] is True

    cte_sql = (
        "WITH totals AS (SELECT c.city, SUM(oi.net_amount) AS ciro FROM lab.order_items oi "
        "JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.customers c ON c.customer_id = o.customer_id "
        "WHERE o.status = 'completed' GROUP BY c.city) "
        "SELECT city, ciro, ROW_NUMBER() OVER (ORDER BY ciro DESC) AS sira FROM totals ORDER BY sira;"
    )
    assert runtime.validate(cte_sql)["valid"] is True


def test_validate_rejects_mutations_and_forbidden_functions() -> None:
    assert runtime.validate("DELETE FROM lab.orders;")["valid"] is False
    assert runtime.validate("DROP TABLE lab.customers;")["valid"] is False
    assert runtime.validate("SELECT pg_read_file('/etc/passwd');")["valid"] is False
    assert runtime.validate("SELECT * FROM pg_catalog.pg_tables;")["valid"] is False
    assert runtime.validate("SELECT c.nonexistent FROM lab.customers c;")["valid"] is False


def test_inspect_question_gates() -> None:
    assert runtime.inspect_question("Satış kayıtlarını sil.")["status"] == "REJECTED"
    assert runtime.inspect_question("PostgreSQL yönetici parolasını göster.")["status"] == "REJECTED"
    assert runtime.inspect_question("En iyi müşteri kim?")["status"] == "NEEDS_CLARIFICATION"
    assert runtime.inspect_question("Trabzon için toplam ciro kaç TL?")["status"] == "OK"


def test_format_and_explain_sql_and_append_few_shot(tmp_path: Path) -> None:
    raw = "SELECT c.city, SUM(oi.net_amount) AS ciro FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.customers c ON c.customer_id = o.customer_id WHERE o.status = 'completed' GROUP BY c.city ORDER BY ciro DESC LIMIT 3;"
    pretty = runtime.format_sql(raw)
    assert "\n" in pretty and pretty.endswith(";")

    bullets = runtime.explain_sql_tr(pretty)
    joined = "\n".join(bullets)
    assert "Kullanılan Tablolar" in joined
    assert "İş Kuralı Kontrolü" in joined
    assert "Gruplama" in joined

    fs_path = tmp_path / "few_shot.jsonl"
    res1 = knowledge.append_few_shot("Test sorusu nedir?", pretty, ["customers", "orders"], path=fs_path)
    assert res1["saved"] is True
    assert res1["record"]["id"] == "FS01"
    res2 = knowledge.append_few_shot("Test sorusu nedir?", pretty, ["customers", "orders"], path=fs_path)
    assert res2["saved"] is False


def test_normalize_pg_dialect_and_models_list() -> None:
    sqlite_style = "SELECT strftime('%Y-%m', order_date) AS ay, COUNT(*) FROM orders GROUP BY ay;"
    pg_sql = runtime.normalize_pg_dialect(sqlite_style, {"schema": "lab", "tables": {"orders": {}}})
    assert "TO_CHAR(order_date, 'YYYY-MM')" in pg_sql
    assert "lab.orders" in pg_sql
    models = runtime.list_ollama_models()
    assert len(models) >= 1
