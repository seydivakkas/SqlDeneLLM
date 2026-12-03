"""Context Builder 2.0 token bütçesi ve sıkıştırma yöneticisi (CB08–CB09)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqldene.baglam_olusturucu.olusturucu import ContextBundle, ContextConfig


def estimate_tokens(text: str) -> int:
    """Metin uzunluğundan yaklaşık token sayısını hesaplar."""
    return max(1, len(text) // 4) if text else 0


def compress(bundle: "ContextBundle") -> "ContextBundle":
    """CB08 — Tekrarlayan iş kurallarını ayıklar ve aşırı uzun ifadeleri kısaltır."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for rule in bundle.rules_section:
        norm = " ".join(rule.split())
        if len(norm) > 220:
            norm = norm[:217].rstrip() + "..."
        key = norm.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(norm)
    bundle.rules_section = cleaned
    return bundle


def fit_budget(bundle: "ContextBundle", cfg: "ContextConfig") -> "ContextBundle":
    """CB09 — Bağlamı input_budget_tokens (4096–8192) sınırı içinde tutmak için gerektiğinde budar."""

    def _current_tokens() -> int:
        payload = json.dumps(
            {
                "schema": bundle.schema_section,
                "joins": bundle.join_section,
                "values": bundle.value_matches,
                "rules": bundle.rules_section,
                "examples": bundle.examples_section,
                "question": bundle.question,
            },
            ensure_ascii=False,
            default=str,
        )
        return estimate_tokens(payload) + 120

    trimmed_parts: list[str] = []
    while _current_tokens() > cfg.input_budget_tokens and len(bundle.examples_section) > 1:
        bundle.examples_section.pop()
        trimmed_parts.append("examples")

    while _current_tokens() > cfg.input_budget_tokens and len(bundle.rules_section) > 1:
        bundle.rules_section.pop()
        trimmed_parts.append("rules")

    while _current_tokens() > cfg.input_budget_tokens and len(bundle.value_matches) > 2:
        bundle.value_matches.pop()
        trimmed_parts.append("value_matches")

    if _current_tokens() > cfg.input_budget_tokens:
        for tinfo in bundle.schema_section.values():
            for cinfo in tinfo.get("columns", {}).values():
                if cinfo.get("samples"):
                    cinfo["samples"] = cinfo["samples"][:1]
        trimmed_parts.append("samples")

    est = _current_tokens()
    bundle.token_report = {
        "estimated_input_tokens": est,
        "input_budget_tokens": cfg.input_budget_tokens,
        "max_new_tokens": cfg.max_new_tokens,
        "within_budget": est <= cfg.input_budget_tokens,
        "trimmed": list(dict.fromkeys(trimmed_parts)),
    }
    return bundle
