"""Mevcut Context Builder köprüsü — çağrıları 5 modüllü Context Builder 2.0 paketine yönlendirir."""

from __future__ import annotations

from typing import Any

from sqldene.baglam_olusturucu import olusturucu as builder


def build_context(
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
    value_matches: list[dict[str, Any]] | None = None,
    semantic_kpis: list[dict[str, Any]] | None = None,
    conversation_history: list[dict[str, Any]] | None = None,
    mode: str = "E1",
    memo_answer: str | None = None,
) -> dict[str, Any]:
    """Toplanan bağlam bileşenlerini Context Builder 2.0 üzerinden birleştirir."""
    bundle = builder.build(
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
        value_matches=value_matches,
        semantic_kpis=semantic_kpis,
        conversation_history=conversation_history,
        mode=mode,
        memo_answer=memo_answer,
    )
    return {
        "question": bundle.question,
        "mode": bundle.mode,
        "schema_name": bundle.schema_name,
        "schema": bundle.schema_section,
        "pruned_table_count": bundle.pruned_table_count,
        "selected_tables": bundle.selected_tables,
        "seed_tables": bundle.seed_tables,
        "relevant_columns": bundle.relevant_columns,
        "join_plan": bundle.join_section,
        "join_ambiguities": bundle.join_plan.get("ambiguities", []),
        "business_rules": bundle.rules_section,
        "few_shot_examples": bundle.examples_section,
        "schema_links": bundle.schema_links,
        "temporal_hints": bundle.temporal_hints,
        "value_matches": bundle.value_matches,
        "semantic_kpis": bundle.semantic_kpis,
        "conversation_history": bundle.conversation_history,
        "conflicts": bundle.conflicts,
        "token_report": bundle.token_report,
        "system_prompt": bundle.system_prompt,
        "prompt": bundle.user_prompt,
        "validation": bundle.validation,
        "cb_trace": bundle.trace,
    }
