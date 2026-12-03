"""Context Builder 2.0 işlem izi kaydedicisi (CB12)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from sqldene.baglam_olusturucu.olusturucu import ContextBundle


def record(bundle: "ContextBundle", step: str, module: str, detail: dict[str, Any]) -> None:
    """Her CB adımının kullandığı bağlam kararlarını ve ölçümlerini işlem izine ekler."""
    bundle.trace.append({
        "step": step,
        "module": module,
        "detail": detail,
    })
