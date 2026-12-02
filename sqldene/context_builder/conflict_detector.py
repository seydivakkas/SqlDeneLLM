"""CB07 — Çelişki tespiti modülü."""

from __future__ import annotations

from sqldene import knowledge
from sqldene.context_builder.contracts import ContextBundle


def detect_conflicts(bundle: ContextBundle) -> ContextBundle:
    """JOIN yol belirsizliklerini ve MeMo-RAG arası olası kural çelişkilerini tespit eder."""
    conflicts: list[dict[str, str]] = []

    for amb in bundle.join_plan.get("ambiguities", []):
        conflicts.append({
            "type": "join_ambiguity",
            "detail": f"{amb.get('target')} tablosu için {amb.get('candidate_count')} eşit uzunlukta JOIN yolu bulundu.",
        })

    if bundle.mode == "E2" and bundle.memo_answer and bundle.business_rules:
        memo_norm = knowledge.normalized(bundle.memo_answer)
        if "iptal" in memo_norm and "dahil edilir" in memo_norm and "haric" not in memo_norm:
            conflicts.append({
                "type": "rule_mismatch",
                "detail": "MeMo yanıtı iptal edilen siparişler konusunda katalog kuralıyla çelişebilir.",
            })

    bundle.conflicts = conflicts
    return bundle
