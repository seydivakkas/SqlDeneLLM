"""L0 Veri Önizleme ve Profil Çıkarıcı."""

from __future__ import annotations

import re
from typing import Any


def _infer_type(values: list[Any]) -> str:
    non_empty = [v for v in values if v is not None and str(v).strip() != ""]
    if not non_empty:
        return "Boş"
    sample = non_empty[0]
    if isinstance(sample, (int, float)):
        return "Sayı"
    s = str(sample).strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
        return "Tarih"
    try:
        float(s)
        return "Sayı"
    except ValueError:
        return "Metin"


def profile_file(file_entry: dict[str, Any], preview_limit: int = 15) -> dict[str, Any]:
    """Dosyanın ilk satırlarını ve sütun bazlı veri profilini döndürür."""
    cols = file_entry.get("cols", [])
    rows = file_entry.get("rows", [])
    profiles: list[dict[str, Any]] = []

    for idx, col in enumerate(cols):
        vals = [r[idx] if idx < len(r) else None for r in rows]
        null_count = sum(1 for v in vals if v is None or str(v).strip() == "")
        unique_count = len(set(vals))
        profiles.append({
            "column": col,
            "inferred_type": _infer_type(vals),
            "null_count": null_count,
            "unique_count": unique_count,
        })

    return {
        "path": file_entry.get("path", ""),
        "total_rows": len(rows),
        "preview_rows": rows[:preview_limit],
        "cols": cols,
        "profiles": profiles,
    }
