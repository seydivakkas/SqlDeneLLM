"""L0 Veri Temizleme Planı: Kaynak kayıtları silmeden güvenli dönüşümler uygular."""

from __future__ import annotations

from typing import Any


def preview_cleaning(files: list[dict[str, Any]], trim_whitespace: bool = True) -> dict[str, Any]:
    """Temizlenecek hücre sayısını ve örnek öncesi/sonrası değişimleri raporlar."""
    dirty_cells = 0
    examples: list[dict[str, str]] = []

    for f in files:
        for row in f.get("rows", []):
            for cell in row:
                if isinstance(cell, str) and cell != cell.strip():
                    dirty_cells += 1
                    if len(examples) < 3:
                        examples.append({
                            "file": f.get("path", ""),
                            "before": repr(cell),
                            "after": repr(cell.strip() if trim_whitespace else cell),
                        })

    return {
        "trim_whitespace": trim_whitespace,
        "dirty_cells": dirty_cells,
        "examples": examples,
        "delete_cancelled": False,
    }


def apply_cleaning(files: list[dict[str, Any]], trim_whitespace: bool = True) -> list[dict[str, Any]]:
    """Kaynak listeyi bozmadan temizlenmiş kopya döndürür (iptal/iade kayıtları korunur)."""
    cleaned: list[dict[str, Any]] = []
    for f in files:
        new_rows = []
        for row in f.get("rows", []):
            new_rows.append([
                cell.strip() if (trim_whitespace and isinstance(cell, str)) else cell
                for cell in row
            ])
        cleaned.append({**f, "rows": new_rows})
    return cleaned
