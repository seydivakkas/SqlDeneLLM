"""CB02 — Önem sıralaması modülü."""

from __future__ import annotations

from sqldene.context_builder.contracts import ContextBundle


def rank(bundle: ContextBundle) -> ContextBundle:
    """Sütun, iş kuralı ve few-shot örnekleri RRF/önem puanına göre sıralar."""
    bundle.relevant_columns = sorted(
        bundle.relevant_columns,
        key=lambda c: (-float(c.get("rrf", 0.0)), c.get("table", ""), c.get("column", "")),
    )
    bundle.business_rules = sorted(
        bundle.business_rules,
        key=lambda r: (-float(r.get("rrf", 0.0)), r.get("id", "")),
    )
    bundle.few_shot_examples = sorted(
        bundle.few_shot_examples,
        key=lambda ex: (-float(ex.get("rrf", 0.0)), ex.get("id", "")),
    )
    return bundle
