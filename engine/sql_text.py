"""SQL biçimlendirme, Türkçe AST açıklama, önizleme özeti ve DDL yardımcıları."""

from __future__ import annotations

import logging
import re
from typing import Any

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

logger = logging.getLogger(__name__)

_SET_OPERATION_TYPES: tuple[type[exp.Expr], ...] = tuple(
    getattr(exp, name)
    for name in ("SetOperation", "Union", "Intersect", "Except")
    if hasattr(exp, name)
)


def is_read_query(node: exp.Expr) -> bool:
    """Kökün SELECT veya yalnızca SELECT'lerden oluşan UNION/INTERSECT/EXCEPT olduğunu doğrular."""
    if isinstance(node, exp.Select):
        return True
    if _SET_OPERATION_TYPES and isinstance(node, _SET_OPERATION_TYPES):
        return isinstance(node.this, exp.Expr) and isinstance(node.expression, exp.Expr) and is_read_query(node.this) and is_read_query(node.expression)
    if isinstance(node, exp.Subquery) and isinstance(node.this, exp.Expr):
        return is_read_query(node.this)
    return False


def first_select(node: exp.Expr) -> exp.Expr:
    """Set operasyonlarında (UNION vb.) ilk SELECT dalını döndürür."""
    cur = node
    while _SET_OPERATION_TYPES and isinstance(cur, _SET_OPERATION_TYPES) and isinstance(cur.this, exp.Expr):
        cur = cur.this
    if isinstance(cur, exp.Subquery) and isinstance(cur.this, exp.Expr):
        cur = cur.this
    return cur


def format_sql(sql: str) -> str:
    """PostgreSQL sorgusunu SQLGlot ile okunaklı, girintili biçime dönüştürür."""
    if not sql or not sql.strip():
        return sql
    try:
        formatted = sqlglot.transpile(sql, read="postgres", write="postgres", pretty=True)
        if formatted:
            out = formatted[0].strip()
            return out if out.endswith(";") else out + ";"
    except SqlglotError as exc:
        logger.debug("SQL biçimlendirme atlandı: %s", exc)
    return sql.strip()


def explain_sql_tr(sql: str) -> list[str]:
    """SQL sorgusunun ne yaptığını SQLGlot AST üzerinden sade Türkçe maddelerle özetler."""
    if not sql or not sql.strip():
        return ["Açıklanacak SQL sorgusu boş."]
    try:
        stmt = sqlglot.parse_one(sql, read="postgres")
    except SqlglotError as exc:
        return [f"SQL ayrıştırılamadı: {exc}"]

    if not is_read_query(stmt):
        return [f"Bu komut bir SELECT sorgusu değil ({type(stmt).__name__}); güvenlik politikası gereği çalıştırılmaz."]

    bullets: list[str] = []
    if _SET_OPERATION_TYPES and isinstance(stmt, _SET_OPERATION_TYPES):
        bullets.append(f"**Küme İşlemi:** `{type(stmt).__name__.upper()}` ile birden fazla SELECT sonucu birleştiriliyor.")
    full_stmt = stmt
    head = first_select(stmt)

    ctes = [cte.alias_or_name for cte in full_stmt.find_all(exp.CTE)]
    if ctes:
        bullets.append(f"**Ara Sorgu (CTE):** `{', '.join(ctes)}` geçici tabloları oluşturuluyor.")

    tables: list[str] = []
    for tbl in full_stmt.find_all(exp.Table):
        name = f"{tbl.db}.{tbl.name}" if tbl.db else tbl.name
        if name and name not in tables and tbl.name not in ctes:
            tables.append(name)
    if tables:
        bullets.append(f"**Kullanılan Tablolar:** {', '.join(f'`{t}`' for t in tables)}")

    joins = list(full_stmt.find_all(exp.Join))
    if joins:
        join_parts: list[str] = []
        for j in joins:
            target = j.this.sql(dialect="postgres") if j.this else ""
            on_expr = j.args.get("on")
            on_txt = f" (`{on_expr.sql(dialect='postgres')}`)" if on_expr else ""
            join_parts.append(f"`{target}`{on_txt}")
        bullets.append(f"**Tablo Birleştirmeleri (JOIN):** {'; '.join(join_parts)}")

    select_exprs = [e.sql(dialect="postgres") for e in head.expressions]
    if select_exprs:
        bullets.append(f"**Seçilen / Hesaplanan Alanlar:** {', '.join(f'`{s}`' for s in select_exprs)}")

    where_clause = head.args.get("where")
    if where_clause is not None:
        w_sql = where_clause.this.sql(dialect="postgres")
        bullets.append(f"**Filtreler (WHERE):** `{w_sql}`")
        if "status" in w_sql.lower() and "completed" in w_sql.lower():
            bullets.append("**İş Kuralı Kontrolü:** Yalnızca tamamlanmış (`status = 'completed'`) siparişler dahil ediliyor.")
        elif any(k in sql.lower() for k in ("net_amount", "ciro", "brut_kar")):
            bullets.append("⚠️ **İş Kuralı Uyarısı:** Tutar/ciro hesaplanıyor ancak `status = 'completed'` filtresi görünmüyor (iptal/iade siparişler karışabilir).")
    elif any(k in sql.lower() for k in ("net_amount", "ciro", "brut_kar")):
        bullets.append("⚠️ **İş Kuralı Uyarısı:** `WHERE` filtresi yok; iptal veya iade siparişler ciroya dahil olabilir.")

    group_clause = head.args.get("group")
    if group_clause is not None:
        g_cols = ", ".join(f"`{e.sql(dialect='postgres')}`" for e in group_clause.expressions)
        bullets.append(f"**Gruplama (GROUP BY):** {g_cols}")

    having_clause = head.args.get("having")
    if having_clause is not None:
        bullets.append(f"**Grup Eşik Filtresi (HAVING):** `{having_clause.this.sql(dialect='postgres')}`")

    order_clause = full_stmt.args.get("order") or head.args.get("order")
    if order_clause is not None:
        o_cols = ", ".join(f"`{e.sql(dialect='postgres')}`" for e in order_clause.expressions)
        bullets.append(f"**Sıralama (ORDER BY):** {o_cols}")

    limit_clause = full_stmt.args.get("limit") or head.args.get("limit")
    if limit_clause is not None:
        bullets.append(f"**Satır Sınırı (LIMIT):** En fazla `{limit_clause.expression.sql(dialect='postgres')}` satır döndürülür.")

    return bullets


def summarize_sql_preview(
    sql: str,
    catalog_data: dict[str, Any] | None = None,
    ctx: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Ek LLM çağrısı yapmadan SQLGlot AST üzerinden önizleme ve insan onayı kartı özeti çıkarır."""
    cat = catalog_data or {}
    default_schema = str(cat.get("schema", "lab"))
    out: dict[str, Any] = {
        "purpose_tr": "Sorgu ayrıştırılamadı.",
        "datasets": [],
        "tables": [],
        "columns": [],
        "joins": [],
        "filters": [],
        "date_ranges": [],
        "kpis": [k.get("name", "") for k in (ctx or {}).get("semantic_kpis", []) if k.get("name")],
        "group_by": [],
        "order_by": [],
        "limit": None,
    }
    if not sql or not sql.strip():
        return out
    try:
        stmt = sqlglot.parse_one(sql, read="postgres")
    except SqlglotError as exc:
        out["purpose_tr"] = f"SQL sözdizimi hatası: {exc}"
        return out
    if not is_read_query(stmt):
        out["purpose_tr"] = f"Bu ifade bir SELECT sorgusu değildir ({type(stmt).__name__})."
        return out
    full_stmt = stmt

    ctes = {cte.alias_or_name.lower() for cte in stmt.find_all(exp.CTE)}
    datasets_used: list[str] = []
    tables_used: list[str] = []
    for tbl in stmt.find_all(exp.Table):
        if tbl.name.lower() in ctes and not tbl.db:
            continue
        sc = tbl.db or default_schema
        fq = f"{sc}.{tbl.name}"
        if sc not in datasets_used:
            datasets_used.append(sc)
        if fq not in tables_used:
            tables_used.append(fq)

    head = first_select(full_stmt)
    cols_used = [e.sql(dialect="postgres") for e in head.expressions]

    joins_used: list[str] = []
    for j in stmt.find_all(exp.Join):
        tgt = j.this.sql(dialect="postgres") if j.this else ""
        on_expr = j.args.get("on")
        joins_used.append(f"{tgt} ON {on_expr.sql(dialect='postgres')}" if on_expr else tgt)

    filters_used: list[str] = []
    date_ranges: list[str] = []
    where_clause = head.args.get("where")
    if where_clause is not None:
        w_txt = where_clause.this.sql(dialect="postgres")
        filters_used.append(w_txt)
        for dm in re.findall(r"\d{4}-\d{2}-\d{2}", w_txt):
            if dm not in date_ranges:
                date_ranges.append(dm)
    for th in (ctx or {}).get("temporal_hints", []):
        rng = f"{th.get('expression')}: {th.get('start')} .. {th.get('end')}"
        if rng not in date_ranges:
            date_ranges.append(rng)

    group_by = [e.sql(dialect="postgres") for e in head.args["group"].expressions] if head.args.get("group") else []
    order_node = full_stmt.args.get("order") or head.args.get("order")
    order_by = [e.sql(dialect="postgres") for e in order_node.expressions] if order_node else []
    limit_node = full_stmt.args.get("limit") or head.args.get("limit")
    limit_val = limit_node.expression.sql(dialect="postgres") if limit_node else None

    tbl_str = ", ".join(tables_used) or default_schema
    purpose_parts = [f"`{tbl_str}` tablosundan"]
    if joins_used:
        purpose_parts.append(f"{len(joins_used)} tablo birleştirmesiyle")
    if filters_used:
        purpose_parts.append("belirtilen filtreler uygulanarak")
    if group_by:
        purpose_parts.append(f"{', '.join(group_by)} kırılımında")
    purpose_parts.append(f"{', '.join(cols_used[:3])}{'...' if len(cols_used) > 3 else ''} sonuçlarını getirir")
    if limit_val:
        purpose_parts.append(f"(en fazla {limit_val} satır)")

    out.update({
        "purpose_tr": " ".join(purpose_parts) + ".",
        "datasets": datasets_used or [default_schema],
        "tables": tables_used,
        "columns": cols_used,
        "joins": joins_used,
        "filters": filters_used,
        "date_ranges": date_ranges,
        "group_by": group_by,
        "order_by": order_by,
        "limit": limit_val,
    })
    return out


def build_create_table_ddl(catalog_data: dict[str, Any], tables: list[str] | None = None) -> str:
    """Self-healing geri beslemesi için ilgili tabloların CREATE TABLE şema metnini üretir."""
    all_tables = catalog_data.get("tables", {})
    target_tables = tables or list(all_tables.keys())
    ddls: list[str] = []
    for tname in target_tables:
        tinfo = all_tables.get(tname)
        if not tinfo:
            continue
        cols = [f"    {cname} {cinfo.get('type', 'TEXT')}" for cname, cinfo in tinfo.get("columns", {}).items()]
        ddls.append(f"CREATE TABLE {tname} (\n" + ",\n".join(cols) + "\n);")
    return "\n\n".join(ddls)
