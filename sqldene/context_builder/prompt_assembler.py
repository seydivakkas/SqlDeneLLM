"""CB10 — Model mesajı birleştirme modülü (Dinamik Şema Budama + 3 Örnek Veri + Göreli Tarih)."""

from __future__ import annotations

from sqldene.context_builder.contracts import ContextBundle


def assemble(bundle: ContextBundle) -> ContextBundle:
    """Budanmış şema, sütun örnekleri, JOIN planı, göreli tarih ipuçları ve iş kurallarından prompt üretir."""
    bundle.system_prompt = (
        "Sen bir PostgreSQL 16 Türkçe Text-to-SQL uzmanısın. "
        "Yalnızca verilen şemadaki tablo ve sütunları kullanarak tek bir geçerli SELECT sorgusu üret. "
        f"Yazma, silme, ATTACH veya DDL komutları üretme. Tablo adlarını şema önekiyle ({bundle.schema_name}.<tablo>) yaz."
    )

    lines: list[str] = [f"Şema ({bundle.schema_name}):"]
    for tname, tinfo in bundle.schema_section.items():
        col_parts: list[str] = []
        for cname, cinfo in tinfo.get("columns", {}).items():
            samples = cinfo.get("samples") or []
            sample_txt = f" [Örnek: {', '.join(repr(s) for s in samples[:3])}]" if samples else ""
            desc_txt = f": {cinfo['description']}" if cinfo.get("description") else ""
            col_parts.append(f"{cname} ({cinfo['type']}){desc_txt}{sample_txt}")
        lines.append(f"- {bundle.schema_name}.{tname}: {tinfo.get('description', '')} | Sütunlar: {', '.join(col_parts)}")

    if bundle.join_section:
        lines.append("\nJOIN Planı:")
        for j in bundle.join_section:
            lines.append(f"- {j}")

    if bundle.temporal_hints:
        lines.append("\nZamansal Çözümleme (Göreli Tarih Aralıkları):")
        for th in bundle.temporal_hints:
            lines.append(f"- '{th['expression']}' → {th['sql_hint']} ({th['start']} .. {th['end']})")

    if bundle.rules_section:
        lines.append("\nKurumsal İş Kuralları:")
        for r in bundle.rules_section:
            lines.append(f"- {r}")

    if bundle.examples_section:
        lines.append("\nÖrnek Soru-SQL Çiftleri:")
        for ex in bundle.examples_section:
            lines.append(f"Soru: {ex['question']}\nSQL: {ex['sql']}")

    lines.append(f"\nKullanıcı Sorusu: {bundle.question}\nYalnızca SQL sorgusunu döndür:")
    bundle.user_prompt = "\n".join(lines)
    return bundle
