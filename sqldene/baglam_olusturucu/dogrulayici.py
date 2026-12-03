"""Context Builder 2.0 çelişki ve bağlam doğrulama modülü (CB07 & CB11)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqldene import bilgi_tabani as knowledge

if TYPE_CHECKING:
    from sqldene.baglam_olusturucu.olusturucu import ContextBundle


def detect_conflicts(bundle: "ContextBundle") -> "ContextBundle":
    """CB07 — JOIN yol belirsizliklerini ve MeMo-RAG arası olası kural çelişkilerini tespit eder."""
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

    if bundle.mode == "E2" and bundle.memo_answer and bundle.semantic_kpis:
        memo_norm = knowledge.normalized(bundle.memo_answer)
        for kpi in bundle.semantic_kpis:
            mf = knowledge.normalized(kpi.get("mandatory_filters", ""))
            if mf and mf not in memo_norm:
                conflicts.append({
                    "type": "kpi_priority",
                    "detail": f"Onaylı KPI '{kpi.get('name')}' zorunlu filtresi MeMo bilgisinden önceliklidir.",
                })

    bundle.conflicts = conflicts
    return bundle


def validate_context(bundle: "ContextBundle") -> "ContextBundle":
    """CB11 — Oluşturulan bağlamın şema, prompt ve token bütçesi açısından geçerliliğini denetler."""
    issues: list[str] = []
    if not bundle.schema_section:
        issues.append("Şema bölümü boş.")
    if not bundle.user_prompt.strip():
        issues.append("Kullanıcı mesajı oluşturulamadı.")
    if bundle.token_report and not bundle.token_report.get("within_budget", True):
        issues.append("Bağlam tahmini token bütçesini aşıyor.")

    bundle.validation = {
        "valid": len(issues) == 0,
        "issues": issues,
        "tables_count": len(bundle.schema_section),
        "rules_count": len(bundle.rules_section),
        "examples_count": len(bundle.examples_section),
        "value_matches_count": len(bundle.value_matches),
    }
    return bundle
