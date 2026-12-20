"""Context Builder 2.0 Pydantic v2 veri sözleşmeleri (değiştirilemez / frozen)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ColumnSpec(BaseModel):
    """Tek bir veritabanı sütunu için doğrulanmış şema sözleşmesi."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    type: str = "TEXT"
    description: str = ""
    samples: tuple[Any, ...] = ()


class TableSpec(BaseModel):
    """Tek bir veritabanı tablosu için doğrulanmış şema sözleşmesi."""

    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)

    schema_name: str | None = Field(default=None, alias="schema")
    description: str = ""
    columns: dict[str, ColumnSpec] = Field(default_factory=dict)


class BusinessRuleSpec(BaseModel):
    """İş kuralı sözleşmesi; `rule` alanı zorunludur ve boş olamaz."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    id: str | None = None
    title: str = ""
    rule: str = Field(min_length=1)
    tables: tuple[str, ...] = ()
    severity: str | None = None


class KpiSpec(BaseModel):
    """Onaylı semantik KPI sözleşmesi; `name` zorunludur, `formula` opsiyoneldir."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    id: str | None = None
    name: str = Field(min_length=1)
    formula: str | None = None
    unit: str | None = None
    description: str = ""
    mandatory_filters: str | None = None
    tables: tuple[str, ...] = ()
    approved: bool = True
