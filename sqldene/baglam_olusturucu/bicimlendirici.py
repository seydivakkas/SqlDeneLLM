"""Context Builder 2.0 biçimlendirici: Şema, JOIN, SQL örnekleri, iş kuralları ve prompt oluşturma."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqldene import bilgi_tabani as knowledge

if TYPE_CHECKING:
    from sqldene.baglam_olusturucu.olusturucu import ContextBundle, ContextConfig


def _clip(text: str, limit: int) -> str:
    clean = " ".join(str(text or "").split())
    if len(clean) <= limit:
        return clean
    return clean[: max(0, limit - 3)].rstrip() + "..."


def build_schema(bundle: "ContextBundle", cfg: "ContextConfig") -> "ContextBundle":
    """CB03 — Yalnızca soruyla ilişkili tabloları ve sütun başına en fazla 3 örnek veriyi bağlama alır."""
    all_tables = bundle.catalog_data.get("tables", {})
    if bundle.mode == "E0":
        target_tables = list(all_tables.keys())
    else:
        target_tables = [t for t in bundle.selected_tables if t in all_tables]
        if not target_tables:
            target_tables = list(all_tables.keys())[:3]

    bundle.pruned_table_count = max(0, len(all_tables) - len(target_tables))
    schema_out: dict[str, Any] = {}
    for tname in target_tables:
        tinfo = all_tables.get(tname)
        if not tinfo:
            continue
        cols_out: dict[str, dict[str, Any]] = {}
        for cname, cinfo in tinfo.get("columns", {}).items():
            raw_samples = list(cinfo.get("samples", []))[: cfg.max_sample_values]
            desc = _clip(cinfo.get("description", ""), cfg.column_desc_limit)
            cols_out[cname] = {
                "type": cinfo.get("type", "TEXT"),
                "description": desc,
                "samples": raw_samples,
            }
        schema_out[tname] = {
            "description": _clip(tinfo.get("description", ""), cfg.table_desc_limit),
            "columns": cols_out,
        }

    bundle.schema_section = schema_out
    return bundle


def build_joins(bundle: "ContextBundle") -> "ContextBundle":
    """CB04 — FK Graph planını PostgreSQL şema nitelikli JOIN koşullarına dönüştürür."""
    if bundle.mode == "E0":
        bundle.join_section = []
        return bundle

    edges = bundle.join_plan.get("edges", [])
    joins: list[str] = []
    for edge in edges:
        joins.append(
            f"{bundle.schema_name}.{edge['from_table']}.{edge['from_column']} = "
            f"{bundle.schema_name}.{edge['to_table']}.{edge['to_column']}"
        )
    bundle.join_section = list(dict.fromkeys(joins))
    return bundle


def select_examples(bundle: "ContextBundle", cfg: "ContextConfig") -> "ContextBundle":
    """CB05 — Soru sızıntısını engelleyerek en fazla N yararlı SQL örneğini seçer."""
    if bundle.mode == "E0":
        bundle.examples_section = []
        return bundle

    q_norm = knowledge.normalized(bundle.question)
    selected: list[dict[str, str]] = []
    seen_sql: set[str] = set()
    for ex in bundle.few_shot_examples:
        ex_q = ex.get("question", "")
        ex_sql = ex.get("sql", "").strip()
        if not ex_sql or knowledge.normalized(ex_q) == q_norm or ex_sql in seen_sql:
            continue
        seen_sql.add(ex_sql)
        selected.append({"id": ex.get("id", ""), "question": ex_q, "sql": ex_sql})
        if len(selected) >= cfg.max_examples:
            break

    bundle.examples_section = selected
    return bundle


def prepare_rules(bundle: "ContextBundle", cfg: "ContextConfig") -> "ContextBundle":
    """CB06 — Deney moduna göre MeMo ve/veya RAG iş kurallarını hazırlar."""
    if bundle.mode == "E0":
        bundle.rules_section = []
        return bundle

    rules: list[str] = []
    if bundle.mode == "E2" and bundle.memo_answer:
        rules.append(f"[MeMo] {bundle.memo_answer.strip()}")

    for r in bundle.business_rules[: cfg.max_rules]:
        text = str(r.get("rule", "")).strip()
        if text:
            rules.append(text)

    bundle.rules_section = list(dict.fromkeys(rules))
    return bundle


def assemble(bundle: "ContextBundle") -> "ContextBundle":
    """CB10 — Budanmış şema, JOIN planı, hücre değerleri, göreli tarih, iş kuralları ve örneklerden prompt üretir."""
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

    if bundle.value_matches:
        lines.append("\nDoğrulanmış Hücre Değerleri (Veritabanından Eşleşenler):")
        for vm in bundle.value_matches[:6]:
            lines.append(f"- {bundle.schema_name}.{vm['table']}.{vm['column']} = {repr(vm['value'])}")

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
