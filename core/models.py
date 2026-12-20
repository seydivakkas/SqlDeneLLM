"""Çekirdek domain tipleri, immutable `ValidatedSQL` ve Pydantic v2 sözleşmeleri."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from core.errors import InvalidSQLError
from sqldene.baglam_olusturucu.modeller import (
    BusinessRuleSpec,
    ColumnSpec,
    KpiSpec,
    TableSpec,
)

_VALIDATED_SQL_TOKEN: object = object()


@dataclass(frozen=True)
class ValidatedSQL:
    """Yalnızca `validate_sql()` factory fonksiyonu üzerinden üretilen doğrulanmış SQL nesnesi."""

    sql: str
    dialect: str
    statement_count: int
    _token: object = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        if self._token is not _VALIDATED_SQL_TOKEN:
            raise TypeError(
                "ValidatedSQL doğrudan oluşturulamaz; yalnızca validate_sql() factory fonksiyonunu kullanın."
            )

    def __str__(self) -> str:
        return self.sql


def make_validated_sql(sql: str, dialect: str, statement_count: int = 1) -> ValidatedSQL:
    """Yalnızca doğrulayıcı (`engine.validator`) tarafından çağrılan dahili üretici."""
    return ValidatedSQL(
        sql=sql,
        dialect=dialect,
        statement_count=statement_count,
        _token=_VALIDATED_SQL_TOKEN,
    )


def assert_validated_sql(sql: Any, *, required_dialect: str | None = None) -> ValidatedSQL:
    """Ham string veya sahte token taşıyan nesneleri yürütme/EXPLAIN öncesinde reddeder."""
    if not isinstance(sql, ValidatedSQL) or sql._token is not _VALIDATED_SQL_TOKEN:
        raise InvalidSQLError(
            "Ham SQL metni doğrudan EXPLAIN veya yürütme fonksiyonlarına verilemez; "
            "önce validate_sql() ile ValidatedSQL nesnesi üretin."
        )
    if sql.statement_count != 1:
        raise InvalidSQLError("Yalnızca tek bir SELECT ifadesi kabul edilir.")
    if required_dialect is not None and sql.dialect != required_dialect:
        raise InvalidSQLError(
            f"SQL lehçesi uyumsuz: beklenen '{required_dialect}', gelen '{sql.dialect}'."
        )
    return sql


__all__ = [
    "BusinessRuleSpec",
    "ColumnSpec",
    "KpiSpec",
    "TableSpec",
    "ValidatedSQL",
    "assert_validated_sql",
    "make_validated_sql",
]
