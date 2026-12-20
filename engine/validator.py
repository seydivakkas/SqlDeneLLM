"""SQLGlot AST doğrulayıcı, güvenlik kapısı, lehçe normalizasyonu ve Türkçe takma ad uyumu."""

from __future__ import annotations

import logging
import re
from typing import Any

import sqlglot
from sqlglot import exp
from sqlglot.errors import OptimizeError, SqlglotError
from sqlglot.optimizer.qualify import qualify

from core.errors import InvalidSQLError
from core.models import ValidatedSQL, make_validated_sql
from engine.sql_text import is_read_query
from sqldene import bilgi_tabani as knowledge, hassas_veri as sensitive_policy

logger = logging.getLogger(__name__)

FORBIDDEN_FUNCTIONS: frozenset[str] = frozenset({
    "pg_read_file", "pg_read_binary_file", "pg_ls_dir", "pg_stat_file", "pg_sleep",
    "dblink", "dblink_exec", "lo_import", "lo_export", "current_setting", "set_config",
    "pg_terminate_backend", "pg_cancel_backend", "pg_reload_conf", "query_to_xml",
})

DANGEROUS_FUNC_PREFIXES: tuple[str, ...] = (
    "pg_", "lo_", "dblink", "brin_", "gin_", "txid_", "query_to_",
)

ALLOWED_PG_FUNCTIONS: frozenset[str] = frozenset({
    "count", "sum", "avg", "min", "max", "coalesce", "nullif", "greatest", "least",
    "round", "ceil", "ceiling", "floor", "abs", "trunc", "mod", "power", "sqrt",
    "lower", "upper", "trim", "btrim", "ltrim", "rtrim", "length", "char_length",
    "substring", "substr", "replace", "split_part", "concat", "concat_ws", "left", "right",
    "to_char", "to_date", "to_timestamp", "date_trunc", "date_part", "extract", "age",
    "now", "current_date", "current_timestamp", "make_date",
    "row_number", "rank", "dense_rank", "lag", "lead", "first_value", "last_value", "ntile",
    "string_agg", "array_agg", "jsonb_agg", "json_agg", "unnest", "cast", "bool_and", "bool_or",
})

FORBIDDEN_SCHEMAS: frozenset[str] = frozenset({"pg_catalog", "information_schema", "pg_toast"})

FORBIDDEN_NODE_TYPES: tuple[type[exp.Expression], ...] = tuple(
    getattr(exp, name)
    for name in (
        "Insert", "Update", "Delete", "Merge", "Create", "Drop", "Alter", "TruncateTable",
        "Command", "Copy", "Grant", "Into", "Lock", "Set", "Use",
    )
    if hasattr(exp, name)
)

_SET_OPERATION_TYPES: tuple[type[exp.Expression], ...] = tuple(
    getattr(exp, name) for name in ("SetOperation", "Union", "Intersect", "Except") if hasattr(exp, name)
)


def _fold_tr_ident(name: str) -> str:
    """Türkçe I/ı ve İ/i büyük-küçük harf farkını AST alias karşılaştırması için eşitler."""
    return name.replace("İ", "i").replace("I", "i").replace("ı", "i").lower()


def _normalize_tr_aliases_for_qualify(stmt: exp.Expr) -> None:
    """SELECT takma adlarıyla (AS ...) sadece Türkçe I/ı farkı olan niteliksiz referansları hizalar."""
    for sel in stmt.find_all(exp.Select):
        alias_by_fold: dict[str, str] = {}
        for proj in sel.expressions:
            if isinstance(proj, exp.Alias) and proj.alias:
                alias_by_fold[_fold_tr_ident(proj.alias)] = proj.alias
        if not alias_by_fold:
            continue
        for clause_key in ("order", "having", "group"):
            clause = sel.args.get(clause_key)
            if clause is None:
                continue
            for col in clause.find_all(exp.Column):
                if col.table:
                    continue
                canonical = alias_by_fold.get(_fold_tr_ident(col.name))
                if canonical and canonical != col.name:
                    col.set("this", exp.to_identifier(canonical, quoted=col.this.quoted if isinstance(col.this, exp.Identifier) else False))


def _projection_names(node: exp.Expr) -> set[str]:
    """SELECT veya set operasyonunun çıktı sütun adlarını (ilk SELECT dalından) döndürür."""
    cur = node
    while _SET_OPERATION_TYPES and isinstance(cur, _SET_OPERATION_TYPES) and isinstance(cur.this, exp.Expr):
        cur = cur.this
    if isinstance(cur, exp.Subquery) and isinstance(cur.this, exp.Expr):
        cur = cur.this
    if isinstance(cur, exp.Select):
        return {p.alias_or_name.lower() for p in cur.expressions if p.alias_or_name}
    return set()


def _unresolved_column_error(stmt: exp.Expr, cat: dict[str, Any]) -> str | None:
    """sqlglot `qualify` ile nitelendirilmemiş/uydurma sütunları yakalar."""
    default_schema = str(cat.get("schema", "lab") or "lab")
    mapping: dict[str, object] = {}
    for tname, tinfo in (cat.get("tables") or {}).items():
        t_schema = str(tinfo.get("schema") or default_schema)
        bare = tname.split(".", 1)[-1]
        cols = {str(c): "TEXT" for c in (tinfo.get("columns") or {}).keys()}
        if cols:
            schema_bucket = mapping.setdefault(t_schema, {})
            if isinstance(schema_bucket, dict):
                schema_bucket[bare] = cols
    if not mapping:
        return None
    copy_stmt = stmt.copy()
    _normalize_tr_aliases_for_qualify(copy_stmt)
    try:
        qualify(
            copy_stmt,
            schema=mapping,
            db=default_schema,
            dialect="postgres",
            validate_qualify_columns=True,
            quote_identifiers=False,
            identify=False,
        )
    except OptimizeError as exc:
        msg = str(exc).split(". Line:", 1)[0]
        if any(ch in msg for ch in "çğıİöşüÇĞÖŞÜ"):
            return f"Bilinmeyen veya belirsiz sütun (Türkçe takma ad kullanmayın, küçük harf ASCII snake_case önerilir): {msg}"
        return f"Bilinmeyen veya belirsiz sütun: {msg}"
    except SqlglotError as exc:
        logger.debug("sqlglot qualify atlandı: %s", exc)
        return None
    return None


def normalize_pg_dialect(sql: str, catalog_data: dict[str, Any] | None = None) -> str:
    """SQLite lehçesindeki çıktıları (strftime, şema öneksiz tablo adları) PostgreSQL'e uyarlar."""
    if not sql or not sql.strip():
        return sql
    s = re.sub(r"strftime\s*\(\s*'%Y-%m'\s*,\s*([^)]+?)\s*\)", r"TO_CHAR(\1, 'YYYY-MM')", sql, flags=re.IGNORECASE)
    s = re.sub(r"strftime\s*\(\s*'%Y'\s*,\s*([^)]+?)\s*\)", r"TO_CHAR(\1, 'YYYY')", s, flags=re.IGNORECASE)
    cat = catalog_data or {}
    schema_name = str(cat.get("schema", "lab"))
    table_names = set(cat.get("tables", {}).keys())
    if schema_name and table_names:
        try:
            stmts = sqlglot.parse(s, read="postgres")
            if len(stmts) != 1 or stmts[0] is None:
                return s
            stmt = stmts[0]
            cte_names = {cte.alias_or_name.lower() for cte in stmt.find_all(exp.CTE)}
            changed = False
            for tbl in stmt.find_all(exp.Table):
                t_low = tbl.name.lower()
                if not tbl.db and t_low in table_names and t_low not in cte_names:
                    tbl.set("db", exp.to_identifier(schema_name))
                    changed = True
            if changed:
                s = stmt.sql(dialect="postgres")
        except SqlglotError as exc:
            logger.debug("Lehçe normalizasyonu atlandı: %s", exc)
    return s


def validate_sql(
    sql: str | ValidatedSQL,
    catalog_data: dict[str, Any] | None = None,
    *,
    dialect: str = "postgres",
) -> ValidatedSQL:
    """SQL metnini AST düzeyinde doğrular ve immutable `ValidatedSQL` nesnesi döndürür."""
    norm_dialect = str(dialect or "postgres").strip().lower()
    if norm_dialect not in {"postgres", "sqlite"}:
        raise InvalidSQLError(f"Desteklenmeyen SQL lehçesi: {dialect}")

    if isinstance(sql, ValidatedSQL):
        from core.models import assert_validated_sql
        raw_sql = assert_validated_sql(sql).sql
    elif isinstance(sql, str):
        raw_sql = sql.strip()
    else:
        raise InvalidSQLError(f"SQL değeri str veya ValidatedSQL olmalıdır; gelen tip: {type(sql).__name__}")

    if not raw_sql:
        raise InvalidSQLError("SQL sorgusu boş olamaz.")

    if norm_dialect == "sqlite":
        if re.match(r"^\s*(attach|detach|pragma|vacuum|drop|update|insert|delete|alter|create)\b", raw_sql, flags=re.IGNORECASE):
            raise InvalidSQLError("Salt okunur sandbox: SELECT dışındaki ifadeler yasaktır.")
        try:
            parsed = sqlglot.parse(raw_sql, read="sqlite")
        except SqlglotError as exc:
            raise InvalidSQLError(f"SQL sözdizimi hatası: {exc}") from exc
        stmts = [p for p in parsed if p is not None]
        if len(stmts) != 1 or not is_read_query(stmts[0]) or any(
            isinstance(n, FORBIDDEN_NODE_TYPES) for n in stmts[0].walk()
        ):
            raise InvalidSQLError("Salt okunur sandbox: Yalnızca tek bir SELECT sorgusu çalıştırılabilir.")
        for node in stmts[0].walk():
            if isinstance(node, exp.Anonymous):
                fn = node.name.lower()
                if fn in FORBIDDEN_FUNCTIONS or fn.startswith(DANGEROUS_FUNC_PREFIXES):
                    raise InvalidSQLError(f"Yasaklı SQL fonksiyonu tespit edildi: {fn}")
        if catalog_data is not None:
            val = validate(raw_sql, catalog_data)
            if not val["valid"]:
                raise InvalidSQLError(str(val["error"]))
        return make_validated_sql(sql=raw_sql, dialect="sqlite", statement_count=1)

    val = validate(raw_sql, catalog_data)
    if not val["valid"]:
        raise InvalidSQLError(str(val["error"]))
    return make_validated_sql(sql=raw_sql, dialect="postgres", statement_count=1)


def validate(sql: str, catalog_data: dict[str, Any] | None = None) -> dict[str, Any]:
    """SQLGlot kullanarak üretilen SQL'in güvenlik, salt-okunurluk ve şema kurallarını denetler."""
    if not sql or not sql.strip():
        return {"valid": False, "error": "Boş SQL sorgusu.", "tables": []}

    if re.match(r"^\s*(attach|detach|pragma|vacuum|copy|call)\b", sql, flags=re.IGNORECASE):
        return {"valid": False, "error": "Salt okunur sorgu kapısı: ATTACH/PRAGMA/COPY yasaktır.", "tables": []}

    cat: dict[str, Any] = catalog_data or knowledge.enrich_catalog()
    schema_name = str(cat.get("schema", "lab")).lower()
    allowed_schemas = {str(s).lower() for s in (cat.get("allowed_schemas") or [schema_name])}
    allowed_tables: dict[str, set[str]] = {}
    allowed_tables_fq: dict[tuple[str, str], set[str]] = {}
    for tname, tinfo in cat.get("tables", {}).items():
        cols_set = {str(c).lower() for c in tinfo.get("columns", {}).keys()}
        t_sc = str(tinfo.get("schema") or schema_name).lower()
        bare_t = str(tname).lower().split(".", 1)[-1]
        allowed_tables_fq[(t_sc, bare_t)] = cols_set
        if t_sc == schema_name or "." not in str(tname):
            allowed_tables[bare_t] = cols_set
        allowed_tables[f"{t_sc}.{bare_t}"] = cols_set

    try:
        statements = sqlglot.parse(sql, read="postgres")
    except SqlglotError as exc:
        return {"valid": False, "error": f"SQL sözdizimi hatası: {exc}", "tables": []}

    if len(statements) != 1 or statements[0] is None:
        return {"valid": False, "error": "Yalnızca tek bir SELECT sorgusuna izin verilir.", "tables": []}

    stmt = statements[0]
    if not is_read_query(stmt):
        return {"valid": False, "error": f"İzin verilmeyen SQL komutu: {type(stmt).__name__}. Yalnızca SELECT izinli.", "tables": []}

    for node in stmt.walk():
        if isinstance(node, FORBIDDEN_NODE_TYPES):
            return {
                "valid": False,
                "error": f"Salt okunur sorgu kapısı: sorgu içinde izin verilmeyen ifade ({type(node).__name__}).",
                "tables": [],
            }

    for func in stmt.find_all(exp.Anonymous, exp.Func):
        candidates: set[str] = set()
        if getattr(func, "name", None):
            candidates.add(str(func.name).lower())
        if hasattr(func, "sql_name"):
            candidates.add(str(func.sql_name()).lower())
        hit = candidates & FORBIDDEN_FUNCTIONS
        if hit:
            return {"valid": False, "error": f"İzin verilmeyen SQL fonksiyonu: {sorted(hit)[0]}", "tables": []}
        for cname in candidates:
            if cname.startswith(DANGEROUS_FUNC_PREFIXES):
                return {"valid": False, "error": f"İzin verilmeyen sistem fonksiyonu: {cname}", "tables": []}
        if isinstance(func, exp.Anonymous):
            anon_name = str(func.name or "").lower()
            if anon_name not in ALLOWED_PG_FUNCTIONS:
                return {"valid": False, "error": f"Yetkisiz/bilinmeyen SQL fonksiyonu: {anon_name}", "tables": []}

    cte_columns: dict[str, set[str]] = {}
    for cte in stmt.find_all(exp.CTE):
        cte_name = cte.alias_or_name.lower()
        alias_node = cte.args.get("alias")
        alias_cols = [str(c.name).lower() for c in (alias_node.columns if alias_node else [])]
        cte_columns[cte_name] = set(alias_cols) or _projection_names(cte.this)

    used_tables: list[str] = []
    alias_map: dict[str, str] = {}
    table_raw_map: dict[str, str] = {}
    for raw_t, tinfo in cat.get("tables", {}).items():
        raw_t_s = str(raw_t)
        t_sc = str(tinfo.get("schema") or schema_name).lower()
        bare_t = raw_t_s.lower().split(".", 1)[-1]
        table_raw_map[raw_t_s.lower()] = raw_t_s
        table_raw_map[bare_t] = raw_t_s
        table_raw_map[f"{t_sc}.{bare_t}"] = raw_t_s

    for tbl in stmt.find_all(exp.Table):
        t_schema = (tbl.db or "").lower()
        t_name = tbl.name.lower()
        if not t_name:
            continue
        if t_schema in FORBIDDEN_SCHEMAS or t_name.startswith("pg_"):
            return {"valid": False, "error": f"Sistem tablosuna erişim yasak: {t_schema}.{t_name}", "tables": []}
        if t_name in cte_columns and not t_schema:
            alias_map[(tbl.alias or t_name).lower()] = t_name
            continue
        if t_schema and t_schema not in allowed_schemas:
            return {"valid": False, "error": f"İzin verilmeyen şema: {t_schema}", "tables": []}
        eff_schema = t_schema or schema_name
        if t_schema:
            if (eff_schema, t_name) not in allowed_tables_fq:
                return {"valid": False, "error": f"Bilinmeyen veya yetkisiz tablo: {eff_schema}.{t_name}", "tables": []}
        elif (eff_schema, t_name) not in allowed_tables_fq and t_name not in allowed_tables:
            return {"valid": False, "error": f"Bilinmeyen veya yetkisiz tablo: {eff_schema}.{t_name}", "tables": []}

        fq_full = f"{eff_schema}.{t_name}"
        fq_key = fq_full if eff_schema != schema_name else t_name
        used_tables.append(fq_key)
        alias_map[(tbl.alias or t_name).lower()] = fq_full if fq_full in allowed_tables else t_name

    for col in stmt.find_all(exp.Column):
        c_name = col.name.lower()
        if c_name == "*":
            continue
        q_alias = (col.table or "").lower()
        if q_alias:
            target = alias_map.get(q_alias, q_alias)
            if target in cte_columns:
                if cte_columns[target] and c_name not in cte_columns[target]:
                    return {"valid": False, "error": f"Bilinmeyen CTE sütunu: {q_alias}.{c_name}", "tables": used_tables}
            elif target in allowed_tables:
                if c_name not in allowed_tables[target]:
                    return {"valid": False, "error": f"Bilinmeyen sütun: {target}.{c_name}", "tables": used_tables}
                raw_t = table_raw_map.get(target, target)
                if sensitive_policy.is_sensitive_column(raw_t, c_name, catalog_data=cat):
                    return {"valid": False, "error": f"Hassas sütuna erişim yasaktır: {target}.{c_name}", "tables": used_tables}
            else:
                return {"valid": False, "error": f"Bilinmeyen tablo/alias referansı: {q_alias}.{c_name}", "tables": used_tables}
        else:
            for ut in used_tables:
                raw_t = table_raw_map.get(ut, ut)
                t_cols = (cat.get("tables") or {}).get(raw_t, {}).get("columns", {})
                if any(str(k).lower() == c_name for k in t_cols.keys()) and sensitive_policy.is_sensitive_column(raw_t, c_name, catalog_data=cat):
                    return {"valid": False, "error": f"Hassas sütuna erişim yasaktır: {ut}.{c_name}", "tables": used_tables}

    for star in stmt.find_all(exp.Star):
        if isinstance(star.parent, exp.Count):
            continue
        star_tbl = ""
        if isinstance(star.parent, exp.Column) and star.parent.table:
            star_tbl = alias_map.get(star.parent.table.lower(), star.parent.table.lower())
        check_tables = [star_tbl] if star_tbl else used_tables
        for ut in check_tables:
            raw_t = table_raw_map.get(ut, ut)
            t_cols = (cat.get("tables") or {}).get(raw_t, {}).get("columns", {})
            sens_cols = sensitive_policy.table_sensitive_columns(raw_t, t_cols, catalog_data=cat)
            if sens_cols:
                return {
                    "valid": False,
                    "error": f"Hassas sütun içeren tabloda SELECT * kullanılamaz: {ut} ({', '.join(sens_cols)})",
                    "tables": used_tables,
                }

    col_err = _unresolved_column_error(stmt, cat)
    if col_err:
        return {"valid": False, "error": col_err, "tables": list(dict.fromkeys(used_tables))}

    return {"valid": True, "error": "", "tables": list(dict.fromkeys(used_tables))}
