"""CB04 — JOIN hazırlama modülü."""

from __future__ import annotations

from sqldene.context_builder.contracts import ContextBundle


def build_joins(bundle: ContextBundle) -> ContextBundle:
    """FK Graph planını Qwen'in doğrudan kullanabileceği JOIN ifadelerine dönüştürür."""
    if bundle.mode == "E0":
        bundle.join_section = []
        return bundle

    edges = bundle.join_plan.get("edges", [])
    joins: list[str] = []
    for edge in edges:
        joins.append(
            f"{bundle.schema_name}.{edge['from_table']}.{edge['from_column']} = "
            f"{bundle.schema_name}.{edge['to_table']}.{edge['to_column']}"
        )
    bundle.join_section = list(dict.fromkeys(joins))
    return bundle
