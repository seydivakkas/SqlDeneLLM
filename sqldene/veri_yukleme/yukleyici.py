"""Genel amaçlı CSV / Excel / JSON -> PostgreSQL şema yükleyici ve örnek İK veri seti üreticisi."""

from __future__ import annotations

import csv
import io
import random
import re
import unicodedata
from pathlib import Path
from typing import Any

import pandas as pd

from sqldene.yapilandirma import ConfigurationError, get_admin_dsn

_ASCII_MAP = str.maketrans({
    "ç": "c",
    "ğ": "g",
    "ı": "i",
    "ö": "o",
    "ş": "s",
    "ü": "u",
})


def sanitize_identifier(name: str, fallback: str = "tablo") -> str:
    """Türkçe dosya/sütun adını güvenli PostgreSQL snake_case tanımlayıcısına çevirir."""
    raw = str(name or "").replace("İ", "i").replace("I", "ı").lower()
    raw = unicodedata.normalize("NFKD", raw)
    raw = "".join(ch for ch in raw if not unicodedata.combining(ch)).translate(_ASCII_MAP)
    raw = re.sub(r"[^a-z0-9]+", "_", raw).strip("_")
    if not raw:
        raw = fallback
    if raw[0].isdigit():
        raw = f"t_{raw}"
    return raw[:55]


ALLOWED_PG_TYPES: tuple[str, ...] = (
    "TEXT",
    "VARCHAR(255)",
    "INTEGER",
    "BIGINT",
    "NUMERIC(14, 2)",
    "DOUBLE PRECISION",
    "BOOLEAN",
    "DATE",
    "TIMESTAMP",
    "TIMESTAMPTZ",
    "JSONB",
)

_PG_TYPE_ALIASES: dict[str, str] = {
    "INT": "INTEGER",
    "INT4": "INTEGER",
    "INT8": "BIGINT",
    "BOOL": "BOOLEAN",
    "FLOAT8": "DOUBLE PRECISION",
    "NUMERIC": "NUMERIC(14, 2)",
    "CHARACTER VARYING": "VARCHAR(255)",
    "TIMESTAMP WITHOUT TIME ZONE": "TIMESTAMP",
    "TIMESTAMP WITH TIME ZONE": "TIMESTAMPTZ",
}


def normalize_pg_type(raw_type: str | None, fallback: str = "TEXT") -> str:
    """Ham PostgreSQL tip adını standart ve izinli bir tipe normalize eder."""
    cleaned = " ".join(str(raw_type or "").strip().upper().split())
    if not cleaned:
        return fallback
    if cleaned in ALLOWED_PG_TYPES:
        return cleaned
    if cleaned in _PG_TYPE_ALIASES:
        return _PG_TYPE_ALIASES[cleaned]
    return fallback


def validate_pg_type(pg_type: str) -> str:
    """Kullanıcı tarafından seçilen PostgreSQL veri tipini beyaz listeye göre doğrular."""
    normalized = normalize_pg_type(pg_type, fallback="")
    if normalized not in ALLOWED_PG_TYPES:
        raise ValueError(f"Desteklenmeyen PostgreSQL veri tipi: {pg_type}")
    return normalized


def _resolve_type_override(
    overrides: dict[Any, Any] | None,
    table_name: str,
    col_name: str,
) -> str | None:
    """Farklı anahtar biçimlerinden ((tablo, sutun), 'tablo.sutun', nested dict) tip tercihini çözer."""
    if not overrides:
        return None
    if (table_name, col_name) in overrides:
        return str(overrides[(table_name, col_name)])
    dotted = f"{table_name}.{col_name}"
    if dotted in overrides:
        return str(overrides[dotted])
    nested = overrides.get(table_name)
    if isinstance(nested, dict) and col_name in nested:
        return str(nested[col_name])
    return None


def _coerce_value_for_pg_type(val: Any, pg_type: str) -> Any:
    """Hücre değerini seçilen PostgreSQL sütun tipine güvenli biçimde dönüştürür."""
    if pd.isna(val):
        return None
    v = val.item() if hasattr(val, "item") else val
    norm_type = normalize_pg_type(pg_type, fallback="TEXT")

    if norm_type in {"TEXT", "VARCHAR(255)"}:
        return str(v)
    if norm_type in {"INTEGER", "BIGINT"}:
        if isinstance(v, bool):
            return int(v)
        if isinstance(v, int):
            return v
        if isinstance(v, float):
            return int(round(v)) if v.is_integer() else int(v)
        s = str(v).strip().replace(" ", "")
        if "," in s and "." not in s:
            s = s.replace(",", ".")
        return int(float(s))
    if norm_type in {"NUMERIC(14, 2)", "DOUBLE PRECISION"}:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v)
        s = str(v).strip().replace(" ", "")
        if "," in s and "." not in s:
            s = s.replace(",", ".")
        elif "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".")
        return float(s)
    if norm_type == "BOOLEAN":
        if isinstance(v, bool):
            return v
        if isinstance(v, (int, float)):
            return bool(v)
        s = str(v).strip().lower()
        if s in {"true", "t", "1", "evet", "e", "yes", "y"}:
            return True
        if s in {"false", "f", "0", "hayır", "hayir", "h", "no", "n"}:
            return False
        return bool(s)
    return v


def infer_pg_type(series: pd.Series) -> str:
    """Pandas serisinden uygun PostgreSQL sütun veri tipini çıkarır."""
    non_null = series.dropna()
    if non_null.empty:
        return "TEXT"
    if pd.api.types.is_bool_dtype(non_null):
        return "BOOLEAN"
    if pd.api.types.is_integer_dtype(non_null):
        return "INTEGER"
    if pd.api.types.is_float_dtype(non_null):
        return "NUMERIC(14, 2)"
    sample_strs = [str(v).strip() for v in non_null.head(30)]
    if sample_strs and all(re.match(r"^\d{4}-\d{2}-\d{2}$", s) for s in sample_strs):
        return "DATE"
    return "TEXT"


def _decode_csv_text(raw_bytes: bytes) -> tuple[str, str]:
    """UTF-8 BOM, UTF-8 ve Türkçe Windows (cp1254 / iso-8859-9) kodlamalarını dener."""
    for enc in ("utf-8-sig", "utf-8", "cp1254", "iso-8859-9", "latin-1"):
        try:
            return raw_bytes.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("latin-1", errors="replace"), "latin-1"


def _detect_csv_delimiter(sample_text: str) -> str:
    """Virgül, noktalı virgül (;), sekme veya dik çizgi ayraçlarını otomatik algılar."""
    lines = [ln for ln in sample_text.splitlines()[:10] if ln.strip()]
    header = lines[0] if lines else sample_text[:1024]
    try:
        dialect = csv.Sniffer().sniff("\n".join(lines[:5]), delimiters=";,\t|")
        if dialect.delimiter in {";", ",", "\t", "|"}:
            return dialect.delimiter
    except (csv.Error, ValueError):
        pass
    counts = {sep: header.count(sep) for sep in (";", ",", "\t", "|")}
    best_sep = max(counts, key=lambda k: counts[k])
    return best_sep if counts[best_sep] > 0 else ","


def _read_delimited(raw_bytes: bytes, forced_sep: str | None = None) -> pd.DataFrame:
    """Türkçe Excel CSV (; ayraçlı, cp1254/utf-8-sig kodlamalı, virgül ondalıklı) dosyalarını okur."""
    text, _ = _decode_csv_text(raw_bytes)
    sep = forced_sep or _detect_csv_delimiter(text)
    decimal = "," if (sep == ";" and re.search(r";\s*-?\d+,\d{1,4}\s*(?:;|$)", text)) else "."
    df = pd.read_csv(io.StringIO(text), sep=sep, decimal=decimal)
    if df.shape[1] == 1 and sep != ";" and ";" in str(df.columns[0]):
        df = pd.read_csv(io.StringIO(text), sep=";", decimal=",")
    return df


def _dedupe_columns(raw_cols: Any) -> list[str]:
    """Sütun adlarını temizler ve yinelenen adlara (_2, _3) soneki ekleyerek benzersizleştirir."""
    seen: dict[str, int] = {}
    out: list[str] = []
    for i, c in enumerate(raw_cols):
        base = sanitize_identifier(c, fallback=f"col_{i}")
        count = seen.get(base, 0) + 1
        seen[base] = count
        if count == 1:
            out.append(base)
        else:
            candidate = f"{base[:50]}_{count}"
            while candidate in seen:
                count += 1
                candidate = f"{base[:50]}_{count}"
            seen[candidate] = 1
            out.append(candidate)
    return out


def parse_uploaded_tables(filename: str, raw_bytes: bytes) -> dict[str, pd.DataFrame]:
    """Yüklenen CSV, TSV, çok sekmeli Excel (.xlsx) veya JSON dosyasını {tablo_adı: DataFrame} sözlüğüne çevirir."""
    stem = Path(filename).stem
    ext = Path(filename).suffix.lower()
    base_name = sanitize_identifier(stem, fallback="tablo")
    out: dict[str, pd.DataFrame] = {}

    if ext == ".csv":
        df = _read_delimited(raw_bytes)
        df.columns = _dedupe_columns(df.columns)
        out[base_name] = df
    elif ext == ".tsv":
        df = _read_delimited(raw_bytes, forced_sep="\t")
        df.columns = _dedupe_columns(df.columns)
        out[base_name] = df
    elif ext == ".xlsx":
        sheets = pd.read_excel(io.BytesIO(raw_bytes), sheet_name=None)
        non_empty = [(sname, sdf) for sname, sdf in sheets.items() if not sdf.empty or len(sdf.columns) > 0]
        if not non_empty:
            raise ValueError("Excel dosyasında okunabilir sayfa bulunamadı.")
        if len(non_empty) == 1:
            _, df = non_empty[0]
            df.columns = _dedupe_columns(df.columns)
            out[base_name] = df
        else:
            for idx, (sname, df) in enumerate(non_empty, start=1):
                clean_sheet = sanitize_identifier(sname, fallback=f"sayfa_{idx}")
                if clean_sheet in {"sayfa1", "sayfa2", "sayfa3", "sheet1", "sheet2", "sheet3"} or clean_sheet in out:
                    tname = sanitize_identifier(f"{base_name}_{clean_sheet}", fallback=f"{base_name}_{idx}")
                else:
                    tname = clean_sheet
                df.columns = _dedupe_columns(df.columns)
                out[tname] = df
    elif ext == ".json":
        df = pd.read_json(io.BytesIO(raw_bytes))
        df.columns = _dedupe_columns(df.columns)
        out[base_name] = df
    else:
        raise ValueError(f"Desteklenmeyen dosya uzantısı: {ext}")

    return out


def parse_uploaded_file(filename: str, raw_bytes: bytes) -> tuple[str, pd.DataFrame]:
    """Yüklenen dosyayı ilk (tablo_adı, DataFrame) çiftine çevirir (geriye dönük uyumlu)."""
    tables = parse_uploaded_tables(filename, raw_bytes)
    first_name = next(iter(tables))
    return first_name, tables[first_name]


def _singular_variants(table_name: str) -> list[str]:
    t = sanitize_identifier(table_name)
    variants = [t]
    if t.endswith("ies") and len(t) > 3:
        variants.append(t[:-3] + "y")
    if t.endswith("s") and len(t) > 2:
        variants.append(t[:-1])
    for suffix in ("lar", "ler"):
        if t.endswith(suffix) and len(t) > len(suffix) + 1:
            variants.append(t[:-len(suffix)])
    return list(dict.fromkeys(variants))


def detect_primary_key(table_name: str, df: pd.DataFrame) -> str | None:
    """Tablo için birincil anahtar (PK) adayını *_id, id, *_no, *_kod veya benzersiz ilk sütundan tespit eder."""
    if df.empty or len(df.columns) == 0:
        return None
    pk_suffixes = ("_id", "_no", "_kod", "_kodu", "_key")
    cols = list(df.columns)
    first_col = cols[0]

    def _is_unique_notna(col: str) -> bool:
        s = df[col]
        return bool(s.notna().all() and s.is_unique)

    # 1. Öncelik: ilk sütun bilinen anahtar desenlerinden biriyse veya tam sayı benzersizse
    if _is_unique_notna(first_col):
        if (
            first_col == "id"
            or first_col.endswith(pk_suffixes)
            or pd.api.types.is_integer_dtype(df[first_col])
        ):
            return first_col

    # 2. Öncelik: tablo adıyla ilişkili PK adayı (ör. users -> user_id, departmanlar -> id/departman_id)
    preferred_names = {"id", f"{table_name}_id"}
    for v in _singular_variants(table_name):
        preferred_names.add(f"{v}_id")
        preferred_names.add(f"{v}_no")
        preferred_names.add(f"{v}_kod")
    for col in cols:
        if col in preferred_names and _is_unique_notna(col):
            return col

    # 3. Öncelik: herhangi bir benzersiz *_id / *_no / *_kod sütunu
    for col in cols:
        if col.endswith(pk_suffixes) and _is_unique_notna(col):
            return col
    return None


def _fk_column_lists(fk: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Tekil veya bileşik FK tanımından kaynak ve hedef sütun listelerini çıkarır."""
    raw_from = fk.get("from_columns")
    if isinstance(raw_from, (list, tuple)):
        from_cols = [str(c).strip() for c in raw_from if str(c).strip()]
    else:
        from_cols = [c.strip() for c in str(fk.get("from_column") or "").split(",") if c.strip()]

    raw_to = fk.get("to_columns")
    if isinstance(raw_to, (list, tuple)):
        to_cols = [str(c).strip() for c in raw_to if str(c).strip()]
    else:
        to_cols = [c.strip() for c in str(fk.get("to_column") or "").split(",") if c.strip()]
    return from_cols, to_cols


def _resolve_pk_override(
    pk_overrides: dict[str, Any] | None,
    table_name: str,
    df: pd.DataFrame,
) -> tuple[bool, list[str]]:
    """Tablo için PK geçersiz kılma kaydı varsa (True, [sütunlar]), yoksa (False, []) döndürür."""
    if not pk_overrides:
        return False, []
    safe_t = sanitize_identifier(table_name)
    for key in (table_name, safe_t):
        if key in pk_overrides:
            cand = pk_overrides[key]
            if not cand:
                return True, []
            raw_list = [cand] if isinstance(cand, str) else list(cand)
            resolved: list[str] = []
            for item in raw_list:
                if not item:
                    continue
                if item in df.columns:
                    col_name = str(item)
                else:
                    safe_cand = sanitize_identifier(str(item), "sutun")
                    if safe_cand not in df.columns:
                        continue
                    col_name = safe_cand
                if col_name not in resolved:
                    resolved.append(col_name)
            return True, resolved
    return False, []


def detect_foreign_keys(
    tables: dict[str, pd.DataFrame],
    verify_subset: bool = True,
    pk_overrides: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """PK/FK sütun adlarına ve isteğe bağlı değer kapsama oranına bakarak tablolar arası FK ilişkilerini tespit eder."""
    pk_by_table: dict[str, set[str]] = {}
    fk_name_map: dict[str, tuple[str, str]] = {}
    for tname, df in tables.items():
        overridden, pk_cols = _resolve_pk_override(pk_overrides, tname, df)
        if not overridden:
            single = detect_primary_key(tname, df)
            pk_cols = [single] if single else []
        if not pk_cols:
            continue
        pk_by_table[tname] = set(pk_cols)
        if len(pk_cols) == 1:
            pk_col = pk_cols[0]
            if pk_col != "id":
                fk_name_map.setdefault(pk_col, (tname, pk_col))
            for variant in _singular_variants(tname):
                fk_name_map.setdefault(f"{variant}_id", (tname, pk_col))
                if pk_col.endswith(("_no", "_kod", "_kodu")):
                    suffix = "_" + pk_col.split("_")[-1]
                    fk_name_map.setdefault(f"{variant}{suffix}", (tname, pk_col))

    fks: list[dict[str, str]] = []
    seen: set[tuple[str, str, str, str]] = set()
    for tname, df in tables.items():
        own_pks = pk_by_table.get(tname, set())
        for col in df.columns:
            if col in own_pks:
                continue
            target = fk_name_map.get(col)
            if not target:
                continue
            to_table, to_col = target
            if to_table == tname:
                continue
            if verify_subset:
                child_vals = df[col].dropna()
                parent_vals = tables[to_table][to_col].dropna()
                if not child_vals.empty and not parent_vals.empty:
                    # Yanlış pozitif FK kısıtlarını önlemek için tip uyumu ve kapsama kontrolü
                    if not set(child_vals.tolist()).issubset(set(parent_vals.tolist())):
                        continue
            key = (tname, col, to_table, to_col)
            if key not in seen:
                seen.add(key)
                fks.append({
                    "from_table": tname,
                    "from_column": col,
                    "to_table": to_table,
                    "to_column": to_col,
                })
    return fks


def list_user_schemas(dsn: str | None = None) -> list[str]:
    """PostgreSQL'deki kullanıcı şemalarını (tablo içeren public dahil) listeler."""
    target_dsn = get_admin_dsn(dsn)
    try:
        import psycopg

        with psycopg.connect(target_dsn, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT s.schema_name
                    FROM information_schema.schemata s
                    WHERE s.schema_name NOT LIKE 'pg_%'
                      AND s.schema_name <> 'information_schema'
                      AND (
                          s.schema_name <> 'public'
                          OR EXISTS (
                              SELECT 1
                              FROM information_schema.tables t
                              WHERE t.table_schema = 'public'
                                AND t.table_type = 'BASE TABLE'
                          )
                      )
                    ORDER BY s.schema_name;
                    """
                )
                found = [r[0] for r in cur.fetchall()]
                return found or ["lab"]
    except (psycopg.Error, OSError, ConfigurationError):
        return ["lab"]


def check_schema_integrity(schema_name: str, dsn: str | None = None) -> dict[str, Any]:
    """Seçili PostgreSQL şemasındaki tüm PK benzersizliği ve FK referans bütünlüğünü canlı kontrol eder."""
    safe_schema = sanitize_identifier(schema_name, "lab")
    target_dsn = get_admin_dsn(dsn)
    try:
        import psycopg
        from psycopg import sql as psql

        with psycopg.connect(target_dsn, connect_timeout=3) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = %s AND table_type = 'BASE TABLE'
                    ORDER BY table_name;
                    """,
                    (safe_schema,),
                )
                tables = [r[0] for r in cur.fetchall()]

                cur.execute(
                    """
                    SELECT
                        c.relname AS table_name,
                        array_agg(a.attname ORDER BY k.ord) AS pk_cols
                    FROM pg_constraint con
                    JOIN pg_class c ON c.oid = con.conrelid
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    JOIN LATERAL unnest(con.conkey) WITH ORDINALITY AS k(attnum, ord) ON TRUE
                    JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = k.attnum
                    WHERE n.nspname = %s AND con.contype = 'p'
                    GROUP BY c.relname
                    ORDER BY c.relname;
                    """,
                    (safe_schema,),
                )
                pk_defs = cur.fetchall()

                pk_results: list[dict[str, Any]] = []
                for tname, pk_cols in pk_defs:
                    cur.execute(
                        psql.SQL("SELECT COUNT(*) FROM {}.{}").format(
                            psql.Identifier(safe_schema), psql.Identifier(tname)
                        )
                    )
                    total_rows = int(cur.fetchone()[0])
                    if len(pk_cols) == 1:
                        distinct_expr = psql.SQL("COUNT(DISTINCT {})").format(psql.Identifier(pk_cols[0]))
                    else:
                        tuple_cols = psql.SQL(", ").join(psql.Identifier(c) for c in pk_cols)
                        distinct_expr = psql.SQL("COUNT(DISTINCT ({}))").format(tuple_cols)
                    cur.execute(
                        psql.SQL("SELECT {} FROM {}.{}").format(
                            distinct_expr, psql.Identifier(safe_schema), psql.Identifier(tname)
                        )
                    )
                    unique_count = int(cur.fetchone()[0])
                    pk_results.append({
                        "table": tname,
                        "columns": list(pk_cols),
                        "unique_count": unique_count,
                        "total_rows": total_rows,
                        "ratio": f"{unique_count}/{total_rows}",
                        "valid": unique_count == total_rows,
                    })

                cur.execute(
                    """
                    SELECT
                        cl_src.relname AS from_table,
                        att_src.attname AS from_column,
                        cl_tgt.relname AS to_table,
                        att_tgt.attname AS to_column
                    FROM pg_constraint con
                    JOIN pg_class cl_src ON cl_src.oid = con.conrelid
                    JOIN pg_namespace ns_src ON ns_src.oid = cl_src.relnamespace
                    JOIN pg_class cl_tgt ON cl_tgt.oid = con.confrelid
                    JOIN pg_attribute att_src
                        ON att_src.attrelid = con.conrelid AND att_src.attnum = con.conkey[1]
                    JOIN pg_attribute att_tgt
                        ON att_tgt.attrelid = con.confrelid AND att_tgt.attnum = con.confkey[1]
                    WHERE ns_src.nspname = %s AND con.contype = 'f'
                    ORDER BY cl_src.relname, att_src.attname;
                    """,
                    (safe_schema,),
                )
                fk_defs = cur.fetchall()

                fk_results: list[dict[str, Any]] = []
                for from_t, from_c, to_t, to_c in fk_defs:
                    cur.execute(
                        psql.SQL(
                            "SELECT COUNT(s.{fc}) AS non_null, COUNT(t.{tc}) AS matched "
                            "FROM {sc}.{ft} s LEFT JOIN {sc}.{tt} t ON s.{fc} = t.{tc} "
                            "WHERE s.{fc} IS NOT NULL"
                        ).format(
                            sc=psql.Identifier(safe_schema),
                            ft=psql.Identifier(from_t),
                            fc=psql.Identifier(from_c),
                            tt=psql.Identifier(to_t),
                            tc=psql.Identifier(to_c),
                        )
                    )
                    non_null, matched = cur.fetchone()
                    non_null_i = int(non_null or 0)
                    matched_i = int(matched or 0)
                    fk_results.append({
                        "from_table": from_t,
                        "from_column": from_c,
                        "to_table": to_t,
                        "to_column": to_c,
                        "matched": matched_i,
                        "total": non_null_i,
                        "ratio": f"{matched_i}/{non_null_i}",
                        "valid": matched_i == non_null_i,
                    })

        all_valid = (
            bool(tables)
            and all(p["valid"] for p in pk_results)
            and all(f["valid"] for f in fk_results)
        )
        return {
            "schema": safe_schema,
            "tables": tables,
            "primary_keys": pk_results,
            "foreign_keys": fk_results,
            "all_valid": all_valid,
            "error": None,
        }
    except (psycopg.Error, OSError, ConfigurationError, ValueError) as exc:
        return {
            "schema": safe_schema,
            "tables": [],
            "primary_keys": [],
            "foreign_keys": [],
            "all_valid": False,
            "error": str(exc),
        }


def load_dataframes_to_postgres(
    schema_name: str,
    tables: dict[str, pd.DataFrame],
    dsn: str | None = None,
    approved_fks: list[dict[str, str]] | None = None,
    column_type_overrides: dict[Any, Any] | None = None,
    pk_overrides: dict[str, str | None] | None = None,
    load_mode: str = "yenile",
) -> dict[str, Any]:
    """Verilen DataFrame sözlüğünü yeni/hedef PostgreSQL şemasına tablo ve onaylı FK olarak yükler."""
    import psycopg
    from psycopg import sql as psql

    safe_schema = sanitize_identifier(schema_name, fallback="ozel_veri")
    if safe_schema in {"pg_catalog", "information_schema", "public"}:
        raise ValueError(f"Sistem şeması üzerine yazılamaz: {safe_schema}")
    if not tables:
        raise ValueError("Yüklenecek en az bir tablo gerekir.")
    mode_norm = str(load_mode or "yenile").strip().lower()
    if mode_norm not in {"yenile", "yeni", "ekle"}:
        raise ValueError(f"Desteklenmeyen yükleme modu: {load_mode} (yenile, yeni, ekle)")

    fks = list(approved_fks) if approved_fks is not None else detect_foreign_keys(tables, pk_overrides=pk_overrides)
    summary_tables: list[dict[str, Any]] = []
    applied_fks: list[dict[str, str]] = []
    failed_fks: list[dict[str, Any]] = []

    target_dsn = get_admin_dsn(dsn)
    with psycopg.connect(target_dsn, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute(psql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(psql.Identifier(safe_schema)))

            # Önce PK sahibi tabloları oluştur
            ordered_names = sorted(
                tables.keys(),
                key=lambda t: sum(1 for fk in fks if fk["from_table"] == t),
            )
            for tname in ordered_names:
                df = tables[tname].copy()
                df.columns = _dedupe_columns(df.columns)
                safe_table = sanitize_identifier(tname)

                cur.execute(
                    """
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema = %s AND table_name = %s
                    """,
                    (safe_schema, safe_table),
                )
                table_exists = cur.fetchone() is not None
                if mode_norm == "yeni" and table_exists:
                    raise ValueError(f"Tablo zaten mevcut ('yeni' modda üzerine yazılamaz): {safe_schema}.{safe_table}")

                overridden_pk, pk_cols = _resolve_pk_override(pk_overrides, safe_table, df)
                if not overridden_pk:
                    overridden_pk, pk_cols = _resolve_pk_override(pk_overrides, tname, df)
                if not overridden_pk:
                    single_pk = detect_primary_key(safe_table, df)
                    pk_cols = [single_pk] if single_pk else []
                col_defs = []
                col_types_map: dict[str, str] = {}
                for col in df.columns:
                    override = _resolve_type_override(
                        column_type_overrides, safe_table, col
                    ) or _resolve_type_override(column_type_overrides, tname, col)
                    pg_type = validate_pg_type(override) if override else infer_pg_type(df[col])
                    col_types_map[col] = pg_type
                    col_defs.append(
                        psql.SQL("{} {}").format(psql.Identifier(col), psql.SQL(pg_type))
                    )
                if pk_cols:
                    pk_idents = psql.SQL(", ").join(psql.Identifier(c) for c in pk_cols)
                    col_defs.append(psql.SQL("PRIMARY KEY ({})").format(pk_idents))

                if mode_norm == "yenile":
                    cur.execute(
                        psql.SQL("DROP TABLE IF EXISTS {}.{} CASCADE").format(
                            psql.Identifier(safe_schema),
                            psql.Identifier(safe_table),
                        )
                    )
                if mode_norm != "ekle" or not table_exists:
                    cur.execute(
                        psql.SQL("CREATE TABLE {}.{} ({})").format(
                            psql.Identifier(safe_schema),
                            psql.Identifier(safe_table),
                            psql.SQL(", ").join(col_defs),
                        )
                    )

                if not df.empty:
                    cols_sql = psql.SQL(", ").join(psql.Identifier(c) for c in df.columns)
                    copy_stmt = psql.SQL("COPY {}.{} ({}) FROM STDIN").format(
                        psql.Identifier(safe_schema),
                        psql.Identifier(safe_table),
                        cols_sql,
                    )
                    col_names = list(df.columns)
                    with conn.transaction():
                        with cur.copy(copy_stmt) as copy:
                            for row in df.itertuples(index=False, name=None):
                                copy.write_row(
                                    tuple(
                                        _coerce_value_for_pg_type(v, col_types_map[col_names[idx]])
                                        for idx, v in enumerate(row)
                                    )
                                )

                summary_tables.append({
                    "table": safe_table,
                    "rows": len(df),
                    "columns": list(df.columns),
                    "column_types": col_types_map,
                    "primary_keys": pk_cols,
                    "primary_key": pk_cols[0] if len(pk_cols) == 1 else (pk_cols if pk_cols else None),
                })

            # Tespit edilen Foreign Key kısıtlarını SAVEPOINT içinde ekle (tekil ve bileşik FK destekli)
            for fk in fks:
                from_cols, to_cols = _fk_column_lists(fk)
                if not from_cols or len(from_cols) != len(to_cols):
                    failed_fks.append({"fk": fk, "error": "Kaynak ve hedef sütun sayıları eşleşmiyor."})
                    continue
                cname = sanitize_identifier(f"fk_{fk['from_table']}_{'_'.join(from_cols)}")
                from_idents = psql.SQL(", ").join(psql.Identifier(c) for c in from_cols)
                to_idents = psql.SQL(", ").join(psql.Identifier(c) for c in to_cols)
                try:
                    with conn.transaction():
                        cur.execute(
                            psql.SQL(
                                "ALTER TABLE {}.{} ADD CONSTRAINT {} FOREIGN KEY ({}) REFERENCES {}.{} ({})"
                            ).format(
                                psql.Identifier(safe_schema),
                                psql.Identifier(fk["from_table"]),
                                psql.Identifier(cname),
                                from_idents,
                                psql.Identifier(safe_schema),
                                psql.Identifier(fk["to_table"]),
                                to_idents,
                            )
                        )
                    applied_fks.append(fk)
                except (psycopg.Error, ValueError, KeyError) as exc:
                    err_line = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
                    failed_fks.append({"fk": fk, "error": err_line})

            # Salt okunur sqldene_reader rolü varsa SELECT yetkisi ver (dış PG veritabanlarında olmayabilir)
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'sqldene_reader';")
            if cur.fetchone():
                cur.execute(
                    psql.SQL("GRANT USAGE ON SCHEMA {} TO sqldene_reader").format(psql.Identifier(safe_schema))
                )
                cur.execute(
                    psql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO sqldene_reader").format(
                        psql.Identifier(safe_schema)
                    )
                )
        conn.commit()

    try:
        from sqldene import veri_setleri as datasets

        datasets.register_dataset(safe_schema)
    except (OSError, ValueError, KeyError):
        pass

    try:
        from sqldene import rag_motoru

        rag_motoru.invalidate_schema_cache(safe_schema)
    except (OSError, ValueError, KeyError, RuntimeError):
        pass

    return {
        "schema": safe_schema,
        "tables": summary_tables,
        "foreign_keys": applied_fks,
        "failed_fks": failed_fks,
        "integrity_ok": len(failed_fks) == 0,
        "load_mode": mode_norm,
    }


def parse_directory_tables(directory: str | Path) -> dict[str, pd.DataFrame]:
    """Yerel bir klasördeki tüm CSV/TSV/XLSX/JSON dosyalarını DataFrame sözlüğüne ayrıştırır."""
    root = Path(directory)
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Klasör bulunamadı: {root}")

    dfs: dict[str, pd.DataFrame] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".csv", ".tsv", ".xlsx", ".json"}:
            continue
        parsed_tables = parse_uploaded_tables(path.name, path.read_bytes())
        for tname, df in parsed_tables.items():
            if tname in dfs:
                dfs[tname] = pd.concat([dfs[tname], df], ignore_index=True)
            else:
                dfs[tname] = df

    if not dfs:
        raise ValueError(f"Klasörde yüklenecek CSV/TSV/XLSX/JSON dosyası bulunamadı: {root}")
    return dfs


def load_directory_to_postgres(
    directory: str | Path,
    schema_name: str,
    dsn: str | None = None,
    approved_fks: list[dict[str, str]] | None = None,
    column_type_overrides: dict[Any, Any] | None = None,
    pk_overrides: dict[str, str | None] | None = None,
) -> dict[str, Any]:
    """Yerel bir klasördeki tüm CSV/TSV/XLSX/JSON dosyalarını okur ve yeni PostgreSQL şemasına yükler."""
    dfs = parse_directory_tables(directory)
    return load_dataframes_to_postgres(
        schema_name=schema_name,
        tables=dfs,
        dsn=dsn,
        approved_fks=approved_fks,
        column_type_overrides=column_type_overrides,
        pk_overrides=pk_overrides,
    )


def sync_demo_fixture_to_postgres(dsn: str | None = None) -> dict[str, int]:
    """Gömülü 512 siparişlik DEMO_FIXTURE verisini canlı PostgreSQL lab şemasına yükler."""
    from kiyaslama import veri_ureticisi as data_factory
    from sqldene import calisma_zamani as runtime

    target_dsn = get_admin_dsn(dsn)
    data_factory.load(runtime.DEMO_FIXTURE, target_dsn)
    return {k: len(v) for k, v in runtime.DEMO_FIXTURE.items()}


def generate_sample_hr_dataset(out_dir: str | Path) -> dict[str, Any]:
    """Satış dışındaki bir alanı test etmek için gerçekçi İK (HR) CSV + Excel veri seti üretir."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(2026)

    departments = pd.DataFrame([
        {"department_id": 1, "department_name": "Mühendislik", "city": "İstanbul", "annual_budget": 4500000.0},
        {"department_id": 2, "department_name": "Pazarlama", "city": "İstanbul", "annual_budget": 2100000.0},
        {"department_id": 3, "department_name": "Finans", "city": "Ankara", "annual_budget": 1800000.0},
        {"department_id": 4, "department_name": "İnsan Kaynakları", "city": "İzmir", "annual_budget": 1200000.0},
        {"department_id": 5, "department_name": "Operasyon", "city": "Bursa", "annual_budget": 2600000.0},
    ])

    first_names = ["Ahmet", "Ayşe", "Mehmet", "Fatma", "Emre", "Zeynep", "Burak", "Elif", "Can", "Selin"]
    last_names = ["Yılmaz", "Kaya", "Demir", "Çelik", "Şahin", "Aydın", "Öztürk", "Arslan", "Koç", "Kurt"]
    roles_by_dept = {
        1: ["Yazılım Mühendisi", "Kıdemli Mühendis", "Veri Bilimci"],
        2: ["Dijital Pazarlama Uzmanı", "Marka Yöneticisi", "İçerik Stratejisti"],
        3: ["Finans Analisti", "Muhasebe Uzmanı", "Bütçe Yöneticisi"],
        4: ["İK Uzmanı", "İşe Alım Uzmanı", "Eğitim Koordinatörü"],
        5: ["Operasyon Uzmanı", "Lojistik Planlamacı", "Süreç Yöneticisi"],
    }
    base_salary = {1: 85000, 2: 62000, 3: 70000, 4: 58000, 5: 60000}

    emp_rows = []
    for eid in range(1, 31):
        dept_id = ((eid - 1) % 5) + 1
        fname = first_names[(eid - 1) % len(first_names)]
        lname = last_names[((eid - 1) * 3) % len(last_names)]
        role = rng.choice(roles_by_dept[dept_id])
        salary = float(base_salary[dept_id] + rng.randint(-6, 18) * 1500)
        year = rng.choice([2022, 2023, 2024, 2025, 2026])
        month = rng.randint(1, 11)
        day = rng.randint(1, 28)
        emp_rows.append({
            "employee_id": eid,
            "full_name": f"{fname} {lname}",
            "department_id": dept_id,
            "role_title": role,
            "salary": salary,
            "hire_date": f"{year}-{month:02d}-{day:02d}",
            "is_active": eid % 7 != 0,
        })
    employees = pd.DataFrame(emp_rows)

    leave_types = ["Yıllık İzin", "Sağlık İzni", "Mazeret İzni"]
    leave_statuses = ["approved", "approved", "approved", "pending", "rejected"]
    leave_rows = []
    for lid in range(1, 46):
        leave_rows.append({
            "leave_id": lid,
            "employee_id": rng.randint(1, 30),
            "leave_type": rng.choice(leave_types),
            "days": rng.randint(1, 10),
            "leave_date": f"2026-{rng.randint(1, 11):02d}-{rng.randint(1, 28):02d}",
            "status": rng.choice(leave_statuses),
        })
    leaves = pd.DataFrame(leave_rows)

    dept_path = out / "departments.xlsx"
    emp_path = out / "employees.csv"
    leave_path = out / "leaves.csv"

    departments.to_excel(dept_path, index=False)
    employees.to_csv(emp_path, index=False, encoding="utf-8")
    leaves.to_csv(leave_path, index=False, encoding="utf-8")

    return {
        "dir": str(out),
        "files": [str(dept_path), str(emp_path), str(leave_path)],
        "tables": {
            "departments": departments,
            "employees": employees,
            "leaves": leaves,
        },
    }
