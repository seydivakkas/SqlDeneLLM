"""İş Kuralı Denetçisi (Semantic Business Rule Linter): Sözdizimi doğru ama iş mantığı eksik SQL'leri uyarır."""

from __future__ import annotations

import re
from typing import Any

from sqldene import bilgi_tabani as knowledge


def lint_sql(
    question: str,
    sql: str,
    schema_name: str = "lab",
    custom_rules: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """Soru ile üretilen SQL'i kurumsal iş kurallarına göre karşılaştırıp uyarı listesi döndürür."""
    if not sql or not sql.strip():
        return []

    q_norm = knowledge.normalized(question)
    sql_low = sql.lower()
    warnings: list[dict[str, str]] = []

    if schema_name == "lab":
        asks_cancelled_or_returned = any(w in q_norm for w in ("iptal", "iade", "cancelled", "returned"))
        asks_metric = any(
            w in q_norm
            for w in ("ciro", "hasilat", "gelir", "kazanc", "brut kar", "kar", "satis adedi", "kac adet", "aktif musteri", "aov", "ortalama siparis")
        )
        uses_sales_tables = any(t in sql_low for t in ("order_items", "orders"))

        if asks_metric and not asks_cancelled_or_returned and uses_sales_tables:
            if "completed" not in sql_low:
                warnings.append({
                    "code": "MISSING_COMPLETED_FILTER",
                    "severity": "high",
                    "message": "Kurumsal kural R01/R02 ihlali: Ciro/kâr/adet hesabında `status = 'completed'` filtresi eksik; iptal veya iade siparişler sonuca karışır.",
                })

        if re.search(r"count\s*\(\s*(?:o\.|orders\.)?customer_id\s*\)", sql_low):
            warnings.append({
                "code": "NON_DISTINCT_CUSTOMER_COUNT",
                "severity": "medium",
                "message": "Kurumsal kural R21 uyarısı: Sipariş tablosunda müşteri sayarken `COUNT(DISTINCT customer_id)` kullanılmalıdır.",
            })

    # Genel Top-N / LIMIT denetimi (tüm şemalar için)
    top_n_match = re.search(r"\b(?:ilk|en\s+cok|en\s+yuksek|en\s+fazla)\s+(\d+)\b", q_norm)
    if top_n_match and "limit" not in sql_low and "row_number" not in sql_low:
        n_val = top_n_match.group(1)
        warnings.append({
            "code": "MISSING_LIMIT",
            "severity": "medium",
            "message": f"Soruda '{n_val}' sınırı belirtilmiş ancak SQL içinde `LIMIT {n_val}` bulunmuyor.",
        })

    # Özel şema kurallarında tanımlı zorunlu SQL ifadelerini kontrol et
    for rule in custom_rules or []:
        must_contain = str(rule.get("must_contain", "")).strip().lower()
        trigger = knowledge.normalized(str(rule.get("trigger", "")))
        if must_contain and (not trigger or trigger in q_norm) and must_contain not in sql_low:
            warnings.append({
                "code": f"CUSTOM_RULE_{rule.get('id', 'X')}",
                "severity": "high",
                "message": f"Özel iş kuralı uyarısı ({rule.get('title', 'Kural')}): SQL içinde `{must_contain}` bekleniyordu.",
            })

    return warnings
