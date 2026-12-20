"""Katalog okuma, servis sağlık kontrolü, şemalar arası katalog ve hücre değeri araması."""

from __future__ import annotations

import logging
import time
import urllib.error
import urllib.request
from typing import Any

import psycopg
from psycopg import sql as psql

from engine.db_pool import get_connection
from engine.llm_client import DEFAULT_OLLAMA_URL
from sqldene import bilgi_tabani as knowledge, hassas_veri as sensitive_policy, rag_motoru as rag
from sqldene.yapilandirma import ConfigurationError, get_reader_dsn

logger = logging.getLogger(__name__)

_SEARCH_STOPWORDS: frozenset[str] = frozenset({
    "ve", "ile", "icin", "gore", "olan", "kac", "nedir", "goster",
    "listele", "toplam", "ortalama", "en", "cok", "ilk", "son",
    "gecen", "ay", "yil", "var", "yok", "kim", "hangileri", "neler",
    "sirada", "azalan", "artan", "kadar", "tane", "adet",
})


def check_services(dsn: str | None = None, ollama_url: str | None = None) -> dict[str, Any]:
    """PostgreSQL, Ollama (Qwen3.5-4B) ve yerel E5 modelinin erişilebilirlik durumunu kontrol eder."""
    pg_ok = False
    pg_error: str | None = None
    try:
        target_dsn = get_reader_dsn(dsn)
        with get_connection(target_dsn, connect_timeout=1) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
                pg_ok = True
    except ConfigurationError as exc:
        pg_ok = False
        pg_error = str(exc)
    except (psycopg.Error, OSError) as exc:
        logger.debug("PostgreSQL erişilemedi: %s", exc)
        pg_ok = False

    ollama_ok = False
    base = (ollama_url or DEFAULT_OLLAMA_URL).rstrip("/").replace("://localhost", "://127.0.0.1")
    try:
        req = urllib.request.Request(f"{base}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=0.6) as resp:
            if resp.status == 200:
                ollama_ok = True
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        logger.debug("Ollama erişilemedi (%s): %s", base, exc)
        ollama_ok = False

    e5_ok = bool(rag.DEFAULT_E5_DIR.exists())
    return {
        "postgres": pg_ok,
        "ollama": ollama_ok,
        "e5_local": e5_ok,
        "mode_label": "CANLI" if (pg_ok and ollama_ok) else "DEMO · Bağlı değil",
        "postgres_error": pg_error,
    }


def live_catalog(dsn: str | None = None, schema: str = "lab") -> dict[str, Any]:
    """PostgreSQL sistem tablolarından seçili şemayı okur; özel şemalarda örnek değerleri de ekler."""
    target_schema = (schema or "lab").strip()
    is_custom = target_schema != "lab"
    base_cat: dict[str, Any] = knowledge.enrich_catalog() if not is_custom else {
        "schema": target_schema,
        "tables": {},
        "foreign_keys": [],
        "business_rules": [],
        "is_custom_schema": True,
    }
    try:
        target_dsn = get_reader_dsn(dsn)
        with get_connection(target_dsn, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT table_name, column_name, data_type
                    FROM information_schema.columns
                    WHERE table_schema = %s
                    ORDER BY table_name, ordinal_position;
                    """,
                    (target_schema,),
                )
                rows = cur.fetchall()
                if not rows:
                    base_cat["is_live"] = False
                    return base_cat

                cur.execute(
                    """
                    SELECT
                        c.relname AS table_name,
                        a.attname AS pk_col
                    FROM pg_constraint con
                    JOIN pg_class c ON c.oid = con.conrelid
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    JOIN unnest(con.conkey) WITH ORDINALITY AS k(attnum, ord) ON TRUE
                    JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = k.attnum
                    WHERE n.nspname = %s AND con.contype = 'p'
                    ORDER BY c.relname, k.ord;
                    """,
                    (target_schema,),
                )
                pk_by_table: dict[str, list[str]] = {}
                for tname_pk, col_pk in cur.fetchall():
                    pk_by_table.setdefault(str(tname_pk), []).append(str(col_pk))

                live_tables: dict[str, Any] = {}
                for tname, cname, dtype in rows:
                    t_str, c_str, d_str = str(tname), str(cname), str(dtype)
                    tentry = live_tables.setdefault(
                        t_str,
                        {
                            "description": f"{target_schema}.{t_str} tablosu",
                            "primary_keys": pk_by_table.get(t_str, []),
                            "columns": {},
                        },
                    )
                    samples: list[Any] = []
                    try:
                        with conn.transaction():
                            cur.execute(
                                psql.SQL("SELECT DISTINCT {} FROM {}.{} WHERE {} IS NOT NULL LIMIT 3").format(
                                    psql.Identifier(c_str),
                                    psql.Identifier(target_schema),
                                    psql.Identifier(t_str),
                                    psql.Identifier(c_str),
                                )
                            )
                            samples = [r[0] for r in cur.fetchall()]
                    except psycopg.Error as exc:
                        logger.debug("Örnek değer okunamadı (%s.%s.%s): %s", target_schema, t_str, c_str, exc)
                        samples = []
                    desc = f"Örnek değerler: {', '.join(str(s) for s in samples)}" if (is_custom and samples) else ""
                    tentry["columns"][c_str] = {"type": d_str.upper(), "description": desc, "samples": samples[:3]}

                cur.execute(
                    """
                    SELECT
                        con.oid AS constraint_oid,
                        src_tbl.relname AS table_name,
                        src_col.attname AS column_name,
                        dst_tbl.relname AS foreign_table_name,
                        dst_col.attname AS foreign_column_name
                    FROM pg_constraint con
                    JOIN pg_class src_tbl ON src_tbl.oid = con.conrelid
                    JOIN pg_namespace ns ON ns.oid = src_tbl.relnamespace
                    JOIN pg_class dst_tbl ON dst_tbl.oid = con.confrelid
                    JOIN unnest(con.conkey) WITH ORDINALITY AS sk(attnum, ord) ON TRUE
                    JOIN unnest(con.confkey) WITH ORDINALITY AS dk(attnum, ord) ON sk.ord = dk.ord
                    JOIN pg_attribute src_col ON src_col.attrelid = src_tbl.oid AND src_col.attnum = sk.attnum
                    JOIN pg_attribute dst_col ON dst_col.attrelid = dst_tbl.oid AND dst_col.attnum = dk.attnum
                    WHERE con.contype = 'f'
                      AND ns.nspname = %s
                    ORDER BY con.oid, sk.ord;
                    """,
                    (target_schema,),
                )
                fk_groups: dict[tuple[Any, str, str], dict[str, Any]] = {}
                for con_oid, ft, fc, tt, tc in cur.fetchall():
                    grp = fk_groups.setdefault(
                        (con_oid, str(ft), str(tt)),
                        {"from_table": str(ft), "to_table": str(tt), "from_cols": [], "to_cols": []},
                    )
                    grp["from_cols"].append(str(fc))
                    grp["to_cols"].append(str(tc))

                live_fks: list[dict[str, Any]] = []
                for grp in fk_groups.values():
                    f_cols: list[str] = grp["from_cols"]
                    t_cols: list[str] = grp["to_cols"]
                    entry: dict[str, Any] = {
                        "from_table": grp["from_table"],
                        "from_column": ", ".join(f_cols),
                        "to_table": grp["to_table"],
                        "to_column": ", ".join(t_cols),
                    }
                    if len(f_cols) > 1:
                        entry["from_columns"] = f_cols
                        entry["to_columns"] = t_cols
                    live_fks.append(entry)
                merged: dict[str, Any] = rag.catalog({
                    "schema": target_schema,
                    "tables": live_tables,
                    "foreign_keys": live_fks,
                    "business_rules": [] if is_custom else None,
                    "is_custom_schema": is_custom,
                    "is_live": True,
                })
                for tname, tinfo in merged.get("tables", {}).items():
                    if tname in pk_by_table:
                        tinfo["primary_keys"] = pk_by_table[tname]
                merged["is_live"] = True
                return merged
    except (ConfigurationError, psycopg.Error, OSError) as exc:
        logger.debug("Canlı katalog okunamadı (%s), yerel kataloga düşülüyor: %s", target_schema, exc)
        base_cat["is_live"] = False
        return base_cat


def build_cross_schema_catalog(
    primary_schema: str,
    extra_schemas: list[str],
    dsn: str | None = None,
) -> dict[str, Any]:
    """Yalnızca onaylanmış veri setleri arası ilişkiler üzerinden birleştirilmiş katalog oluşturur."""
    from sqldene import veri_setleri

    base_cat = live_catalog(dsn=dsn, schema=primary_schema)
    for tinfo in base_cat.get("tables", {}).values():
        tinfo.setdefault("schema", primary_schema)

    if not extra_schemas:
        base_cat["allowed_schemas"] = [primary_schema]
        base_cat["cross_relations"] = []
        return base_cat

    all_rels: list[dict[str, Any]] = veri_setleri.list_cross_dataset_relations()
    extra_set = set(extra_schemas)
    approved_rels = [
        r for r in all_rels
        if (r.get("from_schema") == primary_schema and r.get("to_schema") in extra_set)
        or (r.get("to_schema") == primary_schema and r.get("from_schema") in extra_set)
    ]
    if not approved_rels:
        base_cat["allowed_schemas"] = [primary_schema]
        base_cat["cross_relations"] = []
        base_cat["cross_warning"] = "Seçilen veri setleriyle onaylanmış ilişki bulunamadı; önce '08 · PostgreSQL Veri Merkezi' üzerinden ilişki tanımlayın."
        return base_cat

    allowed_extra_tables: dict[str, set[str]] = {}
    for r in approved_rels:
        for sc_key, tb_key in (("from_schema", "from_table"), ("to_schema", "to_table")):
            sc = str(r.get(sc_key, ""))
            tb = str(r.get(tb_key, ""))
            if sc != primary_schema and sc in extra_set and tb:
                allowed_extra_tables.setdefault(sc, set()).add(tb)

    merged_tables = dict(base_cat.get("tables", {}))
    merged_fks = list(base_cat.get("foreign_keys", []))
    allowed_schemas = [primary_schema]

    for sc, needed_tables in allowed_extra_tables.items():
        ext_cat = live_catalog(dsn=dsn, schema=sc)
        ext_tables = ext_cat.get("tables", {})
        added_any = False
        for tb in needed_tables:
            if tb in ext_tables:
                t_copy = dict(ext_tables[tb])
                t_copy["schema"] = sc
                merged_tables[f"{sc}.{tb}"] = t_copy
                added_any = True
        if added_any and sc not in allowed_schemas:
            allowed_schemas.append(sc)

    for r in approved_rels:
        fs, ft, fc = r["from_schema"], r["from_table"], r["from_column"]
        ts, tt, tc = r["to_schema"], r["to_table"], r["to_column"]
        ft_key = ft if fs == primary_schema else f"{fs}.{ft}"
        tt_key = tt if ts == primary_schema else f"{ts}.{tt}"
        if ft_key in merged_tables and tt_key in merged_tables:
            merged_fks.append({
                "from_table": ft_key,
                "from_column": fc,
                "to_table": tt_key,
                "to_column": tc,
                "from_schema": fs,
                "to_schema": ts,
                "cross_schema": True,
            })

    base_cat["tables"] = merged_tables
    base_cat["foreign_keys"] = merged_fks
    base_cat["allowed_schemas"] = allowed_schemas
    base_cat["cross_relations"] = approved_rels
    return base_cat


def search_cell_values(
    question: str,
    catalog_data: dict[str, Any],
    dsn: str | None = None,
    max_hits: int = 6,
    max_total_seconds: float = 3.0,
) -> list[dict[str, Any]]:
    """Aktif şemanın izinli metin sütunlarında salt okunur ve yetki kontrollü hücre değeri araması yapar."""
    t0 = time.perf_counter()
    schema_name = str(catalog_data.get("schema", "lab") or "lab").strip()
    tables = catalog_data.get("tables") or {}
    if not tables or not question.strip():
        return []

    raw_tokens = [
        t for t in str(knowledge.normalized(question)).split()
        if len(t) >= 3 and t not in _SEARCH_STOPWORDS and not t.isdigit()
    ]
    tokens = list(dict.fromkeys(raw_tokens))[:5]
    if not tokens:
        return []

    text_types = ("TEXT", "VARCHAR", "CHAR", "CHARACTER")
    candidates: list[tuple[str, str]] = []
    for tname, tinfo in tables.items():
        for cname, cinfo in (tinfo.get("columns") or {}).items():
            if sensitive_policy.is_sensitive_column(tname, cname, catalog_data=catalog_data):
                continue
            dtype = str(cinfo.get("type", "TEXT")).upper()
            if any(tt in dtype for tt in text_types):
                candidates.append((str(tname), str(cname)))

    if not candidates:
        return []

    hits: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    try:
        target_dsn = get_reader_dsn(dsn)
        with get_connection(target_dsn, connect_timeout=2) as conn:
            conn.read_only = True
            with conn.cursor() as cur:
                cur.execute("SET LOCAL statement_timeout = '2000ms';")
                for tname, cname in candidates[:12]:
                    for tok in tokens:
                        if len(hits) >= max_hits or (time.perf_counter() - t0) >= max_total_seconds:
                            return hits
                        stmt = psql.SQL(
                            "SELECT DISTINCT {col} FROM {sc}.{tbl} "
                            "WHERE {col} IS NOT NULL "
                            "AND translate({col}::text, 'ÇĞİIÖŞÜÂÎÛçğıöşüâîû', 'CGIIOSUAIUcgiosuaiu') ILIKE %s LIMIT 2"
                        ).format(
                            col=psql.Identifier(cname),
                            sc=psql.Identifier(schema_name),
                            tbl=psql.Identifier(tname),
                        )
                        try:
                            with conn.transaction():
                                cur.execute(stmt, (f"%{tok}%",))
                                found = cur.fetchall()
                            for (val,) in found:
                                val_s = str(val).strip()
                                key = (tname, cname, val_s)
                                if val_s and key not in seen:
                                    seen.add(key)
                                    hits.append({
                                        "table": tname,
                                        "column": cname,
                                        "value": val_s,
                                        "matched_token": tok,
                                    })
                        except psycopg.Error as exc:
                            logger.debug("Hücre araması atlandı (%s.%s): %s", tname, cname, exc)
                            continue
    except (ConfigurationError, psycopg.Error, OSError) as exc:
        logger.debug("Hücre değeri araması başarısız: %s", exc)
        return []
    return hits[:max_hits]
