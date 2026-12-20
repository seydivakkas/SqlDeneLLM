"""Context Builder 2.0 çelişki ve bağlam doğrulama modülü (CB07 & CB11)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqldene import bilgi_tabani as knowledge

if TYPE_CHECKING:
    from sqldene.baglam_olusturucu.olusturucu import ContextBundle


def detect_conflicts(bundle: "ContextBundle") -> "ContextBundle":
    """CB07 — JOIN belirsizlikleri, kural çelişkileri, geçersiz few-shot ve MeMo çelişkilerini tespit eder."""
    import sqlglot

    conflicts: list[dict[str, str]] = []

    for amb in bundle.join_plan.get("ambiguities", []):
        conflicts.append({
            "type": "join_ambiguity",
            "severity": "warning",
            "detail": f"{amb.get('target')} tablosu için {amb.get('candidate_count')} eşit uzunlukta JOIN yolu bulundu.",
        })

    # Birbiriyle çelişen iş kuralları (ör. aynı kural setinde "iptal dahil" ve "iptal haric")
    rules_joined = " | ".join(knowledge.normalized(r) for r in bundle.rules_section)
    if "iptal" in rules_joined and "dahil" in rules_joined and "haric" in rules_joined:
        conflicts.append({
            "type": "rule_self_conflict",
            "severity": "critical",
            "detail": "Seçilen iş kuralları arasında iptal kayıtlarının dahil/hariç tutulması konusunda çelişki var.",
        })

    # Geçersiz veya yazma ifadesi içeren Few-Shot örneklerini ayıkla
    valid_examples = []
    for ex in bundle.examples_section:
        ex_sql = str(ex.get("sql") or "").strip()
        try:
            stmts = sqlglot.parse(ex_sql, read="postgres")
            if len(stmts) == 1 and stmts[0] is not None and stmts[0].key in {"select", "union", "intersect", "except"}:
                valid_examples.append(ex)
                continue
        except (sqlglot.errors.SqlglotError, ValueError, TypeError):
            pass
        conflicts.append({
            "type": "invalid_few_shot",
            "severity": "warning",
            "detail": f"Geçersiz few-shot örneği bağlamdan çıkarıldı ({ex.get('id', '?')}).",
        })
    bundle.examples_section = valid_examples

    if bundle.mode == "E2" and bundle.memo_answer and bundle.business_rules:
        memo_norm = knowledge.normalized(bundle.memo_answer)
        if "iptal" in memo_norm and "dahil edilir" in memo_norm and "haric" not in memo_norm:
            conflicts.append({
                "type": "rule_mismatch",
                "severity": "warning",
                "detail": "MeMo yanıtı iptal edilen siparişler konusunda katalog kuralıyla çelişebilir.",
            })

    if bundle.mode == "E2" and bundle.memo_answer and bundle.semantic_kpis:
        memo_norm = knowledge.normalized(bundle.memo_answer)
        for kpi in bundle.semantic_kpis:
            mf = knowledge.normalized(kpi.get("mandatory_filters", ""))
            if mf and mf not in memo_norm:
                conflicts.append({
                    "type": "kpi_priority",
                    "severity": "warning",
                    "detail": f"Onaylı KPI '{kpi.get('name')}' zorunlu filtresi MeMo bilgisinden önceliklidir.",
                })

    bundle.conflicts = conflicts
    return bundle


def validate_context(bundle: "ContextBundle") -> "ContextBundle":
    """CB11 — Oluşturulan bağlamın şema, prompt, kritik çelişki ve token bütçesi geçerliliğini denetler."""
    issues: list[str] = []
    if not bundle.schema_section:
        issues.append("Şema bölümü boş.")
    if not bundle.user_prompt.strip():
        issues.append("Kullanıcı mesajı oluşturulamadı.")
    if bundle.token_report and not bundle.token_report.get("within_budget", True):
        issues.append("Bağlam tahmini token bütçesini aşıyor.")
    for c in bundle.conflicts:
        if c.get("severity") == "critical":
            issues.append(f"Kritik çelişki: {c.get('detail', '')}")

    bundle.validation = {
        "valid": len(issues) == 0,
        "issues": issues,
        "tables_count": len(bundle.schema_section),
        "rules_count": len(bundle.rules_section),
        "examples_count": len(bundle.examples_section),
        "value_matches_count": len(bundle.value_matches),
    }
    return bundle
