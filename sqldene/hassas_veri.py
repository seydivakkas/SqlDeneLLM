"""Merkezi Hassas Veri ve Sütun Güvenlik Politikası (FAZ 02 — F02.03)."""

from __future__ import annotations

from typing import Any

DEFAULT_SENSITIVE_COL_TOKENS: tuple[str, ...] = (
    "password",
    "passwd",
    "sifre",
    "parola",
    "secret",
    "token",
    "api_key",
    "tckn",
    "tc_kimlik",
    "kimlik_no",
    "ssn",
    "iban",
    "credit_card",
    "kart_no",
    "cvv",
    "telefon",
    "phone",
    "email",
    "eposta",
)


def _norm_col_key(table_name: str, col_name: str) -> str:
    bare_t = str(table_name or "").strip().lower().split(".", 1)[-1]
    bare_c = str(col_name or "").strip().lower()
    return f"{bare_t}.{bare_c}" if bare_t else bare_c


def is_sensitive_column(
    table_name: str,
    col_name: str,
    catalog_data: dict[str, Any] | None = None,
    profile: dict[str, Any] | None = None,
) -> bool:
    """Sütunun merkezi hassas veri politikasına göre gizli/yasaklı olup olmadığını belirler."""
    low_col = str(col_name or "").strip().lower()
    if not low_col or low_col == "*":
        return False

    fq_key = _norm_col_key(table_name, low_col)
    cat = catalog_data or {}
    prof = profile or {}

    allowed_raw = set(cat.get("allowed_sensitive_columns") or []) | set(prof.get("allowed_sensitive_columns") or [])
    allowed = {str(x).strip().lower() for x in allowed_raw}
    if fq_key in allowed or low_col in allowed:
        return False

    explicit_raw = set(cat.get("sensitive_columns") or []) | set(prof.get("sensitive_columns") or [])
    explicit = {str(x).strip().lower() for x in explicit_raw}
    if fq_key in explicit or low_col in explicit:
        return True

    t_cols = (cat.get("tables") or {}).get(table_name, {}).get("columns", {})
    if isinstance(t_cols, dict) and isinstance(t_cols.get(col_name), dict):
        if t_cols[col_name].get("sensitive"):
            return True

    return any(tok in low_col for tok in DEFAULT_SENSITIVE_COL_TOKENS)


def table_sensitive_columns(
    table_name: str,
    columns: list[str] | set[str] | dict[str, Any],
    catalog_data: dict[str, Any] | None = None,
    profile: dict[str, Any] | None = None,
) -> list[str]:
    """Bir tablodaki tüm hassas sütun adlarını sıralı liste olarak döndürür."""
    col_iter = list(columns.keys()) if isinstance(columns, dict) else list(columns)
    return [
        str(c)
        for c in col_iter
        if is_sensitive_column(table_name, str(c), catalog_data=catalog_data, profile=profile)
    ]


def mask_result_rows(
    columns: list[str],
    rows: list[list[Any]],
    table_names: list[str] | None = None,
    catalog_data: dict[str, Any] | None = None,
    profile: dict[str, Any] | None = None,
) -> list[list[Any]]:
    """Sonuç satırlarında hassas sütun değerlerini `***` ile maskeler."""
    if not columns or not rows:
        return rows
    t_list = list(table_names or [""])
    masked_idx: set[int] = set()
    for idx, col in enumerate(columns):
        if any(
            is_sensitive_column(tname, col, catalog_data=catalog_data, profile=profile)
            for tname in t_list
        ):
            masked_idx.add(idx)
    if not masked_idx:
        return rows
    return [
        ["***" if i in masked_idx and val is not None else val for i, val in enumerate(row)]
        for row in rows
    ]
