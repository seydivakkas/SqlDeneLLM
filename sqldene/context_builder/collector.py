"""CB01 — Bilgi toplama modülü."""

from __future__ import annotations

from typing import Any

from sqldene.context_builder.contracts import ContextBundle


def collect(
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
) -> ContextBundle:
    """RAG, göreli tarih çözümleyici ve MeMo çıktılarını tek bir ContextBundle sözleşmesinde toplar."""
    return ContextBundle(
        question=question,
        mode=mode,
        schema_name=catalog_data.get("schema", "lab"),
        catalog_data=catalog_data,
        selected_tables=list(dict.fromkeys(selected_tables)),
        seed_tables=list(dict.fromkeys(seed_tables)),
        relevant_columns=list(relevant_columns),
        join_plan=dict(join_plan or {}),
        business_rules=list(business_rules),
        few_shot_examples=list(few_shot_examples),
        schema_links=list(schema_links or []),
        temporal_hints=list(temporal_hints or []),
        memo_answer=memo_answer,
    )
