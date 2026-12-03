"""L0/L1 Şema Eşleme ve Dinamik İlişki Doğrulama Motoru."""

from __future__ import annotations

from typing import Any

import pandas as pd

from sqldene.veri_yukleme import yukleyici as loader

DEFAULT_COLUMN_MAPPINGS = [
    {"source": "ID / Müşteri_ID / Cari_No / customer_id", "target": "customers.customer_id", "type": "INTEGER"},
    {"source": "Müşteri_Adı / customer_name", "target": "customers.customer_name", "type": "TEXT"},
    {"source": "Şehir / city", "target": "customers.city", "type": "TEXT"},
    {"source": "Ürün_ID / Urun_ID / product_id", "target": "products.product_id", "type": "INTEGER"},
    {"source": "Ürün_Adı / product_name", "target": "products.product_name", "type": "TEXT"},
    {"source": "Maliyet / unit_cost", "target": "products.unit_cost", "type": "NUMERIC(12,2)"},
    {"source": "Siparis_ID / order_id", "target": "orders.order_id", "type": "INTEGER"},
    {"source": "Tarih / order_date", "target": "orders.order_date", "type": "DATE"},
    {"source": "Durum / status", "target": "orders.status", "type": "TEXT"},
    {"source": "Miktar / quantity", "target": "order_items.quantity", "type": "INTEGER"},
    {"source": "Tutar / Net_Tutar / net_amount", "target": "order_items.net_amount", "type": "NUMERIC(12,2)"},
]


def suggested_mappings() -> list[dict[str, str]]:
    """Önerilen kaynak-hedef sütun eşleştirmelerini döndürür."""
    return list(DEFAULT_COLUMN_MAPPINGS)


def dynamic_mappings(
    files: list[dict[str, Any]] | None = None,
    target_schema: str = "ozel_veri",
    catalog_data: dict[str, Any] | None = None,
    staged_tables: dict[str, pd.DataFrame] | None = None,
    type_overrides: dict[str, str] | None = None,
    pk_overrides: dict[str, str | None] | None = None,
) -> list[dict[str, Any]]:
    """Yüklenen dosyalar, hazırlanan tablolar veya aktif PostgreSQL kataloğu için sütun -> hedef tip ve PK eşlemesi üretir."""
    safe_schema = loader.sanitize_identifier(target_schema, "ozel_veri")
    rows: list[dict[str, Any]] = []
    overrides = type_overrides or {}

    def _pick_type(schema_part: str, table_part: str, col_part: str, default_type: str) -> str:
        raw_override = (
            overrides.get(f"{table_part}.{col_part}")
            or overrides.get(f"{schema_part}.{table_part}.{col_part}")
        )
        if raw_override:
            return loader.normalize_pg_type(raw_override, fallback=default_type)
        return default_type

    def _build_df_rows(
        tables_map: dict[str, pd.DataFrame],
        raw_col_lookup: dict[tuple[str, str], str] | None = None,
        file_names: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        fks = loader.detect_foreign_keys(tables_map, pk_overrides=pk_overrides)
        fk_map = {(fk["from_table"], fk["from_column"]): f"{fk['to_table']}.{fk['to_column']}" for fk in fks}
        for tname, df in tables_map.items():
            overridden_pk, pk_cols = loader._resolve_pk_override(pk_overrides, tname, df)
            if not overridden_pk:
                single = loader.detect_primary_key(tname, df)
                pk_cols = [single] if single else []
            pk_set = set(pk_cols)
            src_prefix = file_names.get(tname, tname) if file_names else tname
            for col in df.columns:
                is_pk = col in pk_set
                if is_pk:
                    role = "PK (Bileşik)" if len(pk_set) > 1 else "PK"
                elif (tname, col) in fk_map:
                    role = f"FK → {fk_map[(tname, col)]}"
                else:
                    role = "Sütun"
                raw_col = raw_col_lookup.get((tname, col), col) if raw_col_lookup else col
                inferred = loader.infer_pg_type(df[col])
                out.append({
                    "source": f"{src_prefix} :: {raw_col}",
                    "target": f"{safe_schema}.{tname}.{col}",
                    "type": _pick_type(safe_schema, tname, col, inferred),
                    "pk": is_pk,
                    "role": role,
                })
        return out

    if files:
        tables_map: dict[str, pd.DataFrame] = {}
        raw_col_lookup: dict[tuple[str, str], str] = {}
        file_names: dict[str, str] = {}
        for f in files:
            df = f.get("df")
            if not isinstance(df, pd.DataFrame):
                continue
            tname = loader.sanitize_identifier(str(f.get("table") or f.get("name") or "tablo"))
            clean_cols = [loader.sanitize_identifier(str(c), "sutun") for c in df.columns]
            for raw_c, safe_c in zip(df.columns, clean_cols):
                raw_col_lookup[(tname, safe_c)] = str(raw_c)
            df_clean = df.copy()
            df_clean.columns = clean_cols
            tables_map[tname] = df_clean
            file_names[tname] = str(f.get("name") or tname)

        if tables_map:
            return _build_df_rows(tables_map, raw_col_lookup, file_names)

    if staged_tables:
        tables_map = {}
        raw_col_lookup = {}
        for raw_tname, df in staged_tables.items():
            if not isinstance(df, pd.DataFrame):
                continue
            tname = loader.sanitize_identifier(str(raw_tname or "tablo"))
            clean_cols = [loader.sanitize_identifier(str(c), "sutun") for c in df.columns]
            for raw_c, safe_c in zip(df.columns, clean_cols):
                raw_col_lookup[(tname, safe_c)] = str(raw_c)
            df_clean = df.copy()
            df_clean.columns = clean_cols
            tables_map[tname] = df_clean

        if tables_map:
            return _build_df_rows(tables_map, raw_col_lookup)

    if catalog_data and catalog_data.get("tables"):
        cat_schema = catalog_data.get("schema", safe_schema)
        fk_map = {
            (fk["from_table"], fk["from_column"]): f"{fk['to_table']}.{fk['to_column']}"
            for fk in catalog_data.get("foreign_keys", [])
        }
        raw_tables = catalog_data["tables"]
        if isinstance(raw_tables, dict):
            table_items = [(tname, tinfo) for tname, tinfo in raw_tables.items() if isinstance(tinfo, dict)]
        else:
            table_items = [(t["table"], t) for t in raw_tables if isinstance(t, dict) and "table" in t]

        for tname, tinfo in table_items:
            pk_set = set(tinfo.get("primary_keys") or [])
            raw_cols = tinfo.get("columns", {})
            if isinstance(raw_cols, dict):
                col_items = [
                    (cname, cinfo if isinstance(cinfo, dict) else {"type": cinfo})
                    for cname, cinfo in raw_cols.items()
                ]
            else:
                col_items = [
                    (col["name"], col)
                    for col in raw_cols
                    if isinstance(col, dict) and "name" in col
                ]

            for idx, (cname, col) in enumerate(col_items):
                if cname in pk_set or (not pk_set and idx == 0 and cname.endswith("_id")):
                    role = "PK"
                elif (tname, cname) in fk_map:
                    role = f"FK → {fk_map[(tname, cname)]}"
                else:
                    role = "Sütun"
                base_type = str(col.get("type", "TEXT")).upper()
                rows.append({
                    "source": f"{tname}.{cname}",
                    "target": f"{cat_schema}.{tname}.{cname}",
                    "type": _pick_type(cat_schema, tname, cname, base_type),
                    "pk": role == "PK",
                    "role": role,
                })
        if rows:
            return rows

    return [dict(item, pk=False, role="Önerilen") for item in DEFAULT_COLUMN_MAPPINGS]


def extract_type_overrides(rows: list[dict[str, Any]]) -> dict[str, str]:
    """Düzenlenen şema eşleme tablosundan {tablo.sutun: PostgreSQL_Tipi} sözlüğünü çıkarır."""
    extracted: dict[str, str] = {}
    for row in rows or []:
        target = str(row.get("target") or "").strip()
        parts = [p.strip() for p in target.split(".") if p.strip()]
        if len(parts) >= 3:
            key = f"{parts[-2]}.{parts[-1]}"
        elif len(parts) == 2:
            key = f"{parts[0]}.{parts[1]}"
        else:
            continue
        extracted[key] = loader.normalize_pg_type(row.get("type"), fallback="TEXT")
    return extracted


def extract_pk_overrides(rows: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Düzenlenen şema eşleme tablosundan {tablo: [PK_sutunlari]} sözlüğünü (bileşik PK dahil) çıkarır."""
    pk_map: dict[str, list[str]] = {}
    for row in rows or []:
        target = str(row.get("target") or "").strip()
        parts = [p.strip() for p in target.split(".") if p.strip()]
        if len(parts) >= 3:
            tname, cname = parts[-2], parts[-1]
        elif len(parts) == 2:
            tname, cname = parts[0], parts[1]
        else:
            continue
        pk_cols = pk_map.setdefault(tname, [])
        if row.get("pk") and cname not in pk_cols:
            pk_cols.append(cname)
    return pk_map


def build_staged_catalog(
    schema_name: str,
    tables: dict[str, pd.DataFrame],
    pk_overrides: dict[str, Any] | None = None,
    fks: list[dict[str, str]] | None = None,
    type_overrides: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Hazırlanan (staged_import) tabloları için theme.fk_graph_svg uyumlu katalog sözlüğü üretir."""
    safe_schema = loader.sanitize_identifier(schema_name, "ozel_veri")
    t_overrides = type_overrides or {}
    cat_tables: dict[str, dict[str, Any]] = {}

    for raw_tname, df in (tables or {}).items():
        if not isinstance(df, pd.DataFrame):
            continue
        tname = loader.sanitize_identifier(str(raw_tname or "tablo"))
        overridden_pk, pk_cols = loader._resolve_pk_override(pk_overrides, tname, df)
        if not overridden_pk:
            single = loader.detect_primary_key(tname, df)
            pk_cols = [single] if single else []
        cols_dict: dict[str, dict[str, Any]] = {}
        for col in df.columns:
            col_s = str(col)
            inferred = loader.infer_pg_type(df[col])
            ov = t_overrides.get(f"{tname}.{col_s}") or t_overrides.get(f"{safe_schema}.{tname}.{col_s}")
            pg_type = loader.normalize_pg_type(ov, fallback=inferred) if ov else inferred
            cols_dict[col_s] = {"type": pg_type}
        cat_tables[tname] = {
            "primary_keys": pk_cols,
            "columns": cols_dict,
        }

    resolved_fks = (
        list(fks)
        if fks is not None
        else loader.detect_foreign_keys(tables or {}, pk_overrides=pk_overrides)
    )
    return {
        "schema": safe_schema,
        "is_live": False,
        "tables": cat_tables,
        "foreign_keys": resolved_fks,
    }


def _attach_legacy_keys(result: dict[str, Any]) -> dict[str, Any]:
    """Mevcut lab şeması testleri ve özet kartları için geriye dönük uyumlu anahtarları korur."""
    pk_map = {p["table"]: p["ratio"] for p in result.get("primary_keys", [])}
    fk_map = {
        (f["from_table"], f["to_table"]): f["ratio"]
        for f in result.get("foreign_keys", [])
    }
    if "customers" in pk_map:
        result["customers_pk_unique"] = pk_map["customers"]
    if "products" in pk_map:
        result["products_pk_unique"] = pk_map["products"]
    if "orders" in pk_map:
        result["orders_pk_unique"] = pk_map["orders"]
    if ("orders", "customers") in fk_map:
        result["orders_to_customers_fk"] = fk_map[("orders", "customers")]
    if ("order_items", "orders") in fk_map:
        result["items_to_orders_fk"] = fk_map[("order_items", "orders")]
    if ("order_items", "products") in fk_map:
        result["items_to_products_fk"] = fk_map[("order_items", "products")]
    return result


def validate_integrity(
    fixture: dict[str, Any] | None = None,
    schema: str | None = None,
    dsn: str | None = None,
    pk_overrides: dict[str, str | None] | None = None,
    approved_fks: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Herhangi bir aktif PostgreSQL şeması veya bellek içi tablo sözlüğü için PK/FK bütünlüğünü doğrular."""
    if schema:
        live = loader.check_schema_integrity(schema, dsn=dsn)
        if not live.get("error") and live.get("tables"):
            live["source"] = "postgresql"
            return _attach_legacy_keys(live)

    if not fixture:
        return {
            "schema": schema or "unknown",
            "tables": [],
            "primary_keys": [],
            "foreign_keys": [],
            "all_valid": False,
            "source": "empty",
        }

    dfs: dict[str, pd.DataFrame] = {}
    for tname, rows in fixture.items():
        if isinstance(rows, pd.DataFrame):
            df = rows.copy()
        else:
            df = pd.DataFrame(rows or [])
        df.columns = [loader.sanitize_identifier(str(c), "sutun") for c in df.columns]
        dfs[loader.sanitize_identifier(str(tname), "tablo")] = df

    pk_results: list[dict[str, Any]] = []
    for tname, df in dfs.items():
        overridden_pk, pk_cols = loader._resolve_pk_override(pk_overrides, tname, df)
        if not overridden_pk:
            single = loader.detect_primary_key(tname, df)
            if not single and len(df.columns) > 0:
                single = df.columns[0]
            pk_cols = [single] if single else []
        if pk_cols:
            total = len(df)
            non_null = int(df[pk_cols].notna().all(axis=1).sum())
            uniq = int(df.dropna(subset=pk_cols).drop_duplicates(subset=pk_cols).shape[0])
            pk_results.append({
                "table": tname,
                "columns": pk_cols,
                "unique_count": uniq,
                "total_rows": total,
                "ratio": f"{uniq}/{total}",
                "valid": non_null == total and uniq == total,
            })

    if approved_fks is not None:
        fks = []
        for fk in approved_fks:
            ft = fk.get("from_table")
            tt = fk.get("to_table")
            if ft not in dfs or tt not in dfs:
                continue
            from_cols, to_cols = loader._fk_column_lists(fk)
            if (
                from_cols
                and len(from_cols) == len(to_cols)
                and all(c in dfs[ft].columns for c in from_cols)
                and all(c in dfs[tt].columns for c in to_cols)
            ):
                fks.append(fk)
    else:
        fks = loader.detect_foreign_keys(dfs, verify_subset=False, pk_overrides=pk_overrides)
    fk_results: list[dict[str, Any]] = []
    for fk in fks:
        ft = fk["from_table"]
        tt = fk["to_table"]
        from_cols, to_cols = loader._fk_column_lists(fk)
        child_df = dfs[ft][from_cols].dropna()
        parent_tuples = set(dfs[tt][to_cols].dropna().itertuples(index=False, name=None))
        matched = sum(1 for row in child_df.itertuples(index=False, name=None) if row in parent_tuples)
        total = int(len(child_df))
        fk_results.append({
            "from_table": ft,
            "from_column": ", ".join(from_cols),
            "from_columns": from_cols,
            "to_table": tt,
            "to_column": ", ".join(to_cols),
            "to_columns": to_cols,
            "matched": matched,
            "total": total,
            "ratio": f"{matched}/{total}",
            "valid": matched == total,
        })

    all_valid = (
        bool(dfs)
        and all(p["valid"] for p in pk_results)
        and all(f["valid"] for f in fk_results)
    )
    return _attach_legacy_keys({
        "schema": schema or "fixture",
        "tables": list(dfs.keys()),
        "primary_keys": pk_results,
        "foreign_keys": fk_results,
        "all_valid": all_valid,
        "source": "memory",
    })
