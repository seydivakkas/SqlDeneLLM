"""Context Builder 2.0 veri sözleşmeleri."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ContextBundle:
    """CB01–CB12 aşamaları boyunca aktarılan yapılandırılmış bağlam paketi."""

    question: str
    mode: str = "E1"
    schema_name: str = "lab"
    catalog_data: dict[str, Any] = field(default_factory=dict)
    selected_tables: list[str] = field(default_factory=list)
    seed_tables: list[str] = field(default_factory=list)
    relevant_columns: list[dict[str, Any]] = field(default_factory=list)
    join_plan: dict[str, Any] = field(default_factory=dict)
    business_rules: list[dict[str, Any]] = field(default_factory=list)
    few_shot_examples: list[dict[str, Any]] = field(default_factory=list)
    schema_links: list[dict[str, str]] = field(default_factory=list)
    temporal_hints: list[dict[str, Any]] = field(default_factory=list)
    memo_answer: str | None = None

    # Üretilen bölümler
    schema_section: dict[str, Any] = field(default_factory=dict)
    pruned_table_count: int = 0
    join_section: list[str] = field(default_factory=list)
    examples_section: list[dict[str, Any]] = field(default_factory=list)
    rules_section: list[str] = field(default_factory=list)
    conflicts: list[dict[str, str]] = field(default_factory=list)
    token_report: dict[str, Any] = field(default_factory=dict)
    system_prompt: str = ""
    user_prompt: str = ""
    validation: dict[str, Any] = field(default_factory=dict)
    trace: list[dict[str, Any]] = field(default_factory=list)
