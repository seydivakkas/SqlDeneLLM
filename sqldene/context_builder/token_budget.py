"""CB09 — Token kapasitesi yönetimi modülü."""

from __future__ import annotations

from sqldene.context_builder.config import ContextConfig
from sqldene.context_builder.contracts import ContextBundle


def _estimate_tokens(text: str, chars_per_token: int) -> int:
    return max(1, (len(text) + chars_per_token - 1) // chars_per_token) if text else 0


def _bundle_text_size(bundle: ContextBundle) -> int:
    parts = [bundle.question]
    for tname, tinfo in bundle.schema_section.items():
        parts.append(tname + " " + tinfo.get("description", ""))
        for cname, cinfo in tinfo.get("columns", {}).items():
            parts.append(cname + " " + cinfo.get("type", "") + " " + cinfo.get("description", ""))
    parts.extend(bundle.join_section)
    parts.extend(bundle.rules_section)
    for ex in bundle.examples_section:
        parts.append(ex.get("question", "") + " " + ex.get("sql", ""))
    return sum(len(p) for p in parts)


def fit_budget(bundle: ContextBundle, config: ContextConfig | None = None) -> ContextBundle:
    """Bağlamın 4096 token model kapasitesine (512 üretim payı hariç) sığmasını sağlar."""
    cfg = config or ContextConfig()
    budget = cfg.input_budget_tokens
    trimmed_items = 0

    while True:
        est = max(1, _bundle_text_size(bundle) // cfg.chars_per_token)
        if est <= budget:
            break
        if len(bundle.examples_section) > 1:
            bundle.examples_section.pop()
            trimmed_items += 1
        elif len(bundle.rules_section) > 1:
            bundle.rules_section.pop()
            trimmed_items += 1
        elif bundle.examples_section:
            bundle.examples_section.pop()
            trimmed_items += 1
        else:
            break

    final_est = _estimate_tokens("x" * _bundle_text_size(bundle), cfg.chars_per_token)
    bundle.token_report = {
        "max_context_tokens": cfg.max_context_tokens,
        "generation_reserve": cfg.generation_reserve_tokens,
        "input_budget_tokens": budget,
        "estimated_input_tokens": final_est,
        "within_budget": final_est <= budget,
        "trimmed_items": trimmed_items,
    }
    return bundle
