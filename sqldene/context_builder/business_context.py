"""CB06 — Kurumsal iş kuralları hazırlama modülü."""

from __future__ import annotations

from sqldene.context_builder.config import ContextConfig
from sqldene.context_builder.contracts import ContextBundle


def prepare_rules(bundle: ContextBundle, config: ContextConfig | None = None) -> ContextBundle:
    """Moda göre (E0 boş, E1 RAG kuralları, E2 MeMo yanıtı) iş kurallarını düzenler."""
    if bundle.mode == "E0":
        bundle.rules_section = []
        return bundle

    cfg = config or ContextConfig()
    rules: list[str] = []

    if bundle.mode == "E2" and bundle.memo_answer:
        rules.append(f"[MeMo Kurumsal Bellek] {bundle.memo_answer.strip()}")
    else:
        for r in bundle.business_rules[: cfg.max_rules]:
            text = r.get("rule", "").strip()
            if text:
                rules.append(f"[{r.get('id', 'Kural')}] {text}")

    bundle.rules_section = rules
    return bundle
