"""CB03 — Dinamik Şema Budama (Schema Pruning) ve Sütun Başına En Fazla 3 Örnek Veri Hazırlama."""

from __future__ import annotations

from typing import Any

from sqldene.context_builder.config import ContextConfig
from sqldene.context_builder.contracts import ContextBundle


def _clip(text: str, limit: int) -> str:
    clean = " ".join(str(text or "").split())
    if len(clean) <= limit:
        return clean
    return clean[: max(0, limit - 3)].rstrip() + "..."


def build_schema(bundle: ContextBundle, config: ContextConfig | None = None) -> ContextBundle:
    """Yalnızca soruyla ilişkili tabloları ve sütun başına en fazla 3 örnek veriyi bağlama alır."""
    cfg = config or ContextConfig()
    all_tables = bundle.catalog_data.get("tables", {})

    if bundle.mode == "E0":
        target_tables = list(all_tables.keys())
    else:
        target_tables = [t for t in bundle.selected_tables if t in all_tables]
        if not target_tables:
            target_tables = list(all_tables.keys())[:3]

    bundle.pruned_table_count = max(0, len(all_tables) - len(target_tables))

    schema_out: dict[str, Any] = {}
    for tname in target_tables:
        tinfo = all_tables.get(tname)
        if not tinfo:
            continue
        cols_out: dict[str, dict[str, Any]] = {}
        for cname, cinfo in tinfo.get("columns", {}).items():
            raw_samples = list(cinfo.get("samples", []))[: cfg.max_sample_values]
            desc = _clip(cinfo.get("description", ""), cfg.column_desc_limit)
            cols_out[cname] = {
                "type": cinfo.get("type", "TEXT"),
                "description": desc,
                "samples": raw_samples,
            }
        schema_out[tname] = {
            "description": _clip(tinfo.get("description", ""), cfg.table_desc_limit),
            "columns": cols_out,
        }

    bundle.schema_section = schema_out
    return bundle
