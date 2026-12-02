"""Context Builder 2.0 ana yönetici modülü (CB01–CB12 orkestrasyonu)."""

from __future__ import annotations

from typing import Any

from sqldene.context_builder import (
    business_context,
    collector,
    compressor,
    conflict_detector,
    few_shot_context,
    join_context,
    prompt_assembler,
    relevance,
    schema_context,
    token_budget,
    trace,
    validator,
)
from sqldene.context_builder.config import ContextConfig
from sqldene.context_builder.contracts import ContextBundle


def build(
    question: str,
    catalog_data: dict[str, Any],
    selected_tables: list[str],
    seed_tables: list[str],
    relevant_columns: list[dict[str, Any]],
    join_plan: dict[str, Any],
    business_rules: list[dict[str, Any]],
    few_shot_examples: list[dict[str, Any]],
    schema_links: list[dict[str, str]] | None = None,
    temporal_hints: list[dict[str, Any]] | None = None,
    mode: str = "E1",
    memo_answer: str | None = None,
    config: ContextConfig | None = None,
) -> ContextBundle:
    """CB01–CB12 adımlarını sırayla çalıştırarak ContextBundle üretir."""
    cfg = config or ContextConfig()

    bundle = collector.collect(
        question=question,
        catalog_data=catalog_data,
        selected_tables=selected_tables,
        seed_tables=seed_tables,
        relevant_columns=relevant_columns,
        join_plan=join_plan,
        business_rules=business_rules,
        few_shot_examples=few_shot_examples,
        schema_links=schema_links,
        temporal_hints=temporal_hints,
        mode=mode,
        memo_answer=memo_answer,
    )
    trace.record(bundle, "CB01", "collector", {"tables": len(bundle.selected_tables), "temporal": len(bundle.temporal_hints), "mode": mode})

    bundle = relevance.rank(bundle)
    trace.record(bundle, "CB02", "relevance", {"ranked_columns": len(bundle.relevant_columns)})

    bundle = schema_context.build_schema(bundle, cfg)
    trace.record(bundle, "CB03", "schema_context", {
        "kept_tables": list(bundle.schema_section.keys()),
        "pruned_tables": bundle.pruned_table_count,
    })

    bundle = join_context.build_joins(bundle)
    trace.record(bundle, "CB04", "join_context", {"joins": len(bundle.join_section)})

    bundle = few_shot_context.select_examples(bundle, cfg)
    trace.record(bundle, "CB05", "few_shot_context", {"examples": len(bundle.examples_section)})

    bundle = business_context.prepare_rules(bundle, cfg)
    trace.record(bundle, "CB06", "business_context", {"rules": len(bundle.rules_section)})

    bundle = conflict_detector.detect_conflicts(bundle)
    trace.record(bundle, "CB07", "conflict_detector", {"conflicts": len(bundle.conflicts)})

    bundle = compressor.compress(bundle)
    trace.record(bundle, "CB08", "compressor", {"rules_after": len(bundle.rules_section)})

    bundle = token_budget.fit_budget(bundle, cfg)
    trace.record(bundle, "CB09", "token_budget", dict(bundle.token_report))

    bundle = prompt_assembler.assemble(bundle)
    trace.record(bundle, "CB10", "prompt_assembler", {"prompt_chars": len(bundle.user_prompt)})

    bundle = validator.validate_context(bundle)
    trace.record(bundle, "CB11", "validator", dict(bundle.validation))

    trace.record(bundle, "CB12", "trace", {"total_steps": len(bundle.trace) + 1})
    return bundle
