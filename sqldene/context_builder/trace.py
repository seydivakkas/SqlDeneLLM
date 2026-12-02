"""CB12 — Bağlam oluşturma işlem kayıtları (trace) modülü."""

from __future__ import annotations

from typing import Any

from sqldene.context_builder.contracts import ContextBundle


def record(bundle: ContextBundle, step_code: str, name: str, summary: dict[str, Any]) -> ContextBundle:
    """Her CB adımının iz kaydını bundle.trace listesine ekler."""
    bundle.trace.append({
        "step": step_code,
        "module": name,
        "summary": summary,
    })
    return bundle
