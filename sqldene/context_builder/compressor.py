"""CB08 — Bilgi sıkıştırma modülü."""

from __future__ import annotations

from sqldene.context_builder.contracts import ContextBundle


def compress(bundle: ContextBundle) -> ContextBundle:
    """Mükerrer kuralları, boş satırları ve gereksiz boşlukları temizler."""
    bundle.rules_section = list(dict.fromkeys(" ".join(r.split()) for r in bundle.rules_section if r.strip()))
    bundle.join_section = list(dict.fromkeys(" ".join(j.split()) for j in bundle.join_section if j.strip()))
    return bundle
