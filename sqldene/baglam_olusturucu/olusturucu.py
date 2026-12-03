"""Context Builder 2.0 ana orkestratörü (5 modüllü sade yapı: builder, formatter, budget, validator, trace)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqldene.baglam_olusturucu import butce as budget, bicimlendirici as formatter, izleme as trace, dogrulayici as validator


@dataclass(frozen=True)
class ContextConfig:
    """Context Builder 2.0 kapasite ve kırpma ayarları (4096–8192 bağlam sınırı)."""

    input_budget_tokens: int = 4096
    max_new_tokens: int = 512
    max_examples: int = 3
    max_rules: int = 3
    max_sample_values: int = 3
    table_desc_limit: int = 120
    column_desc_limit: int = 90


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
    value_matches: list[dict[str, Any]] = field(default_factory=list)
    semantic_kpis: list[dict[str, Any]] = field(default_factory=list)
    conversation_history: list[dict[str, Any]] = field(default_factory=list)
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


def _rank_relevance(bundle: ContextBundle) -> ContextBundle:
    """CB02 — İlgili sütunları RRF skoruna göre önem sırasına koyar."""
    bundle.relevant_columns = sorted(
        bundle.relevant_columns,
        key=lambda c: (-float(c.get("rrf", 0.0)), -float(c.get("bm25", 0.0))),
    )
    return bundle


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
    value_matches: list[dict[str, Any]] | None = None,
    semantic_kpis: list[dict[str, Any]] | None = None,
    conversation_history: list[dict[str, Any]] | None = None,
    mode: str = "E1",
    memo_answer: str | None = None,
    config: ContextConfig | None = None,
) -> ContextBundle:
    """CB01–CB12 sorumluluklarını 5 sade modül üzerinden çalıştırarak ContextBundle üretir."""
    cfg = config or ContextConfig()

    bundle = ContextBundle(
        question=question.strip(),
        mode=mode,
        schema_name=catalog_data.get("schema", "lab"),
        catalog_data=catalog_data,
        selected_tables=list(selected_tables),
        seed_tables=list(seed_tables),
        relevant_columns=list(relevant_columns),
        join_plan=dict(join_plan),
        business_rules=list(business_rules),
        few_shot_examples=list(few_shot_examples),
        schema_links=list(schema_links or []),
        temporal_hints=list(temporal_hints or []),
        value_matches=list(value_matches or []),
        semantic_kpis=list(semantic_kpis or []),
        conversation_history=list(conversation_history or []),
        memo_answer=memo_answer,
    )
    trace.record(bundle, "CB01", "builder", {"tables": len(bundle.selected_tables), "values": len(bundle.value_matches), "mode": mode})

    bundle = _rank_relevance(bundle)
    trace.record(bundle, "CB02", "builder", {"ranked_columns": len(bundle.relevant_columns)})

    bundle = formatter.build_schema(bundle, cfg)
    trace.record(bundle, "CB03", "formatter", {"kept_tables": list(bundle.schema_section.keys()), "pruned_tables": bundle.pruned_table_count})

    bundle = formatter.build_joins(bundle)
    trace.record(bundle, "CB04", "formatter", {"joins": len(bundle.join_section)})

    bundle = formatter.select_examples(bundle, cfg)
    trace.record(bundle, "CB05", "formatter", {"examples": len(bundle.examples_section)})

    bundle = formatter.prepare_rules(bundle, cfg)
    trace.record(bundle, "CB06", "formatter", {"rules": len(bundle.rules_section)})

    bundle = validator.detect_conflicts(bundle)
    trace.record(bundle, "CB07", "validator", {"conflicts": len(bundle.conflicts)})

    bundle = budget.compress(bundle)
    trace.record(bundle, "CB08", "budget", {"rules_after": len(bundle.rules_section)})

    bundle = budget.fit_budget(bundle, cfg)
    trace.record(bundle, "CB09", "budget", dict(bundle.token_report))

    bundle = formatter.assemble(bundle)
    trace.record(bundle, "CB10", "formatter", {"prompt_chars": len(bundle.user_prompt)})

    bundle = validator.validate_context(bundle)
    trace.record(bundle, "CB11", "validator", dict(bundle.validation))

    trace.record(bundle, "CB12", "trace", {"total_steps": len(bundle.trace) + 1})
    return bundle
