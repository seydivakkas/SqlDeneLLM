"""CB11 — Bağlam bütünlüğü doğrulama modülü."""

from __future__ import annotations

from sqldene.context_builder.contracts import ContextBundle


def validate_context(bundle: ContextBundle) -> ContextBundle:
    """Oluşturulan bağlamın şema, prompt ve token bütçesi açısından geçerliliğini denetler."""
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
    }
    return bundle
