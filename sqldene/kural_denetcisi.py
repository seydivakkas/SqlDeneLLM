"""İş Kuralı Denetçisi (Semantic Business Rule Linter): Sözdizimi doğru ama iş mantığı eksik SQL'leri uyarır."""

from __future__ import annotations

import re
from typing import Any

import sqlglot
from sqlglot import exp

from sqldene import bilgi_tabani as knowledge


def _rule_is_active(rule: dict[str, Any]) -> bool:
    if rule.get("approved") is False:
        return False
    st = str(rule.get("status") or "ONAYLI").strip().upper()
    return st not in {"TASLAK", "DRAFT", "PASIF", "DEPRECATED", "INACTIVE"}


def lint_sql(
    question: str,
    sql: str,
    schema_name: str = "lab",
    custom_rules: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """Soru ile üretilen SQL'i AST ve kurumsal iş kurallarına göre denetleyip uyarı listesi döndürür."""
    if not sql or not sql.strip():
        return []

    q_norm = knowledge.normalized(question)
    sql_low = sql.lower()
    warnings: list[dict[str, str]] = []

    try:
        stmt = sqlglot.parse_one(sql, read="postgres")
    except (sqlglot.errors.SqlglotError, ValueError):
        stmt = None

    if schema_name == "lab":
        asks_cancelled_or_returned = any(w in q_norm for w in ("iptal", "iade", "cancelled", "returned"))
        asks_metric = any(
            w in q_norm
            for w in ("ciro", "hasilat", "gelir", "kazanc", "brut kar", "kar", "satis adedi", "kac adet", "aktif musteri", "aov", "ortalama siparis")
        )
        if stmt is not None:
            table_names = {t.name.lower() for t in stmt.find_all(exp.Table)}
            uses_sales_tables = bool(table_names & {"order_items", "orders"})
            where_texts = [w.sql(dialect="postgres").lower() for w in stmt.find_all(exp.Where)]
            has_completed_filter = any("completed" in wt for wt in where_texts)
        else:
            uses_sales_tables = any(t in sql_low for t in ("order_items", "orders"))
            has_completed_filter = "completed" in sql_low

        if asks_metric and not asks_cancelled_or_returned and uses_sales_tables and not has_completed_filter:
            warnings.append({
                "code": "MISSING_COMPLETED_FILTER",
                "severity": "high",
                "rule_class": "ZORUNLU_KURAL",
                "message": "Kurumsal kural R01/R02 ihlali: Ciro/kâr/adet hesabında `status = 'completed'` filtresi eksik; iptal veya iade siparişler sonuca karışır.",
            })

        non_distinct_cust = False
        if stmt is not None:
            for cnt in stmt.find_all(exp.Count):
                if not isinstance(cnt.this, exp.Distinct) and "customer_id" in cnt.sql(dialect="postgres").lower():
                    non_distinct_cust = True
                    break
        elif re.search(r"count\s*\(\s*(?:o\.|orders\.)?customer_id\s*\)", sql_low):
            non_distinct_cust = True

        if non_distinct_cust:
            warnings.append({
                "code": "NON_DISTINCT_CUSTOMER_COUNT",
                "severity": "medium",
                "rule_class": "TAVSIYE_KURALI",
                "message": "Kurumsal kural R21 uyarısı: Sipariş tablosunda müşteri sayarken `COUNT(DISTINCT customer_id)` kullanılmalıdır.",
            })

    # Genel Top-N / LIMIT denetimi (AST Limit / Window üzerinden)
    top_n_match = re.search(r"\b(?:ilk|en\s+cok|en\s+yuksek|en\s+fazla)\s+(\d+)\b", q_norm)
    if top_n_match:
        has_limit_ast = (
            bool(list(stmt.find_all(exp.Limit))) or bool(list(stmt.find_all(exp.Window)))
            if stmt is not None
            else ("limit" in sql_low or "row_number" in sql_low)
        )
        if not has_limit_ast:
            n_val = top_n_match.group(1)
            warnings.append({
                "code": "MISSING_LIMIT",
                "severity": "medium",
                "rule_class": "TAVSIYE_KURALI",
                "message": f"Soruda '{n_val}' sınırı belirtilmiş ancak SQL içinde `LIMIT {n_val}` bulunmuyor.",
            })

    # Sıralama yönü denetimi (AST Ordered üzerinden)
    if stmt is not None:
        ordered_nodes = list(stmt.find_all(exp.Ordered))
        if ordered_nodes:
            if re.search(r"\bazalan\b", q_norm) and not any(o.args.get("desc") for o in ordered_nodes):
                warnings.append({
                    "code": "ORDER_DIRECTION_MISMATCH",
                    "severity": "medium",
                    "rule_class": "TAVSIYE_KURALI",
                    "message": "Soruda azalan sıralama istendi ancak `ORDER BY ... DESC` bulunmuyor.",
                })
            elif re.search(r"\bartan\b", q_norm) and all(o.args.get("desc") for o in ordered_nodes):
                warnings.append({
                    "code": "ORDER_DIRECTION_MISMATCH",
                    "severity": "medium",
                    "rule_class": "TAVSIYE_KURALI",
                    "message": "Soruda artan sıralama istendi ancak `ORDER BY ... ASC` yerine `DESC` kullanılmış.",
                })

    # Yalnızca onaylı/aktif özel şema kurallarını denetle
    for rule in custom_rules or []:
        if not _rule_is_active(rule):
            continue
        must_contain = str(rule.get("must_contain", "")).strip().lower()
        trigger = knowledge.normalized(str(rule.get("trigger", "")))
        if must_contain and (not trigger or trigger in q_norm) and must_contain not in sql_low:
            warnings.append({
                "code": f"CUSTOM_RULE_{rule.get('id', 'X')}",
                "severity": "high",
                "rule_class": str(rule.get("rule_class") or "ZORUNLU_KURAL"),
                "message": f"Özel iş kuralı uyarısı ({rule.get('title', 'Kural')}): SQL içinde `{must_contain}` bekleniyordu.",
            })

    return warnings
