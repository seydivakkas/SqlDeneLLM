"""CB05 — Few-Shot örnek seçimi modülü."""

from __future__ import annotations

from sqldene import knowledge
from sqldene.context_builder.config import ContextConfig
from sqldene.context_builder.contracts import ContextBundle


def select_examples(bundle: ContextBundle, config: ContextConfig | None = None) -> ContextBundle:
    """Soru sızıntısını engelleyerek en fazla 3 yararlı SQL örneğini seçer."""
    if bundle.mode == "E0":
        bundle.examples_section = []
        return bundle

    cfg = config or ContextConfig()
    q_norm = knowledge.normalized(bundle.question)
    selected: list[dict[str, str]] = []
    seen_sql: set[str] = set()

    for ex in bundle.few_shot_examples:
        ex_q = ex.get("question", "")
        ex_sql = ex.get("sql", "").strip()
        if not ex_sql or knowledge.normalized(ex_q) == q_norm or ex_sql in seen_sql:
            continue
        seen_sql.add(ex_sql)
        selected.append({"id": ex.get("id", ""), "question": ex_q, "sql": ex_sql})
        if len(selected) >= cfg.max_examples:
            break

    bundle.examples_section = selected
    return bundle
