"""Genel amaçlı CSV / Excel / JSON -> PostgreSQL şema yükleyici ve örnek İK veri seti üreticisi."""

from __future__ import annotations

import io
import os
import random
import re
import unicodedata
from pathlib import Path
from typing import Any

import pandas as pd

DEFAULT_ADMIN_DSN = os.getenv(
    "SQLDENE_ADMIN_DSN",
    "postgresql://sqldene_admin:sqldene_dev_password@localhost:55432/sqldene",
)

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


def parse_uploaded_file(filename: str, raw_bytes: bytes) -> tuple[str, pd.DataFrame]:
    """Yüklenen CSV, Excel (.xlsx) veya JSON dosyasını (tablo_adı, DataFrame) çiftine çevirir."""
    stem = Path(filename).stem
    ext = Path(filename).suffix.lower()
    tname = sanitize_identifier(stem, fallback="tablo")

    if ext == ".csv":
        df = pd.read_csv(io.BytesIO(raw_bytes))
    elif ext == ".tsv":
        df = pd.read_csv(io.BytesIO(raw_bytes), sep="\t")
    elif ext == ".xlsx":
        df = pd.read_excel(io.BytesIO(raw_bytes))
    elif ext == ".json":
        df = pd.read_json(io.BytesIO(raw_bytes))
    else:
        raise ValueError(f"Desteklenmeyen dosya uzantısı: {ext}")

    df.columns = [sanitize_identifier(c, fallback=f"col_{i}") for i, c in enumerate(df.columns)]
    return tname, df


def detect_foreign_keys(tables: dict[str, pd.DataFrame]) -> list[dict[str, str]]:
    """*_id sütun adlarına bakarak tablolar arası olası PK/FK ilişkilerini otomatik tespit eder."""
    pk_owner: dict[str, str] = {}
    for tname, df in tables.items():
        if len(df.columns) > 0:
            first_col = df.columns[0]
            if first_col.endswith("_id") and df[first_col].is_unique:
                pk_owner[first_col] = tname

    fks: list[dict[str, str]] = []
    for tname, df in tables.items():
        for idx, col in enumerate(df.columns):
            if idx == 0:
                continue
            if col in pk_owner and pk_owner[col] != tname:
                fks.append({
                    "from_table": tname,
                    "from_column": col,
                    "to_table": pk_owner[col],
                    "to_column": col,
                })
    return fks


def list_user_schemas(dsn: str | None = None) -> list[str]:
    """PostgreSQL'deki kullanıcı şemalarını (lab + yüklenen şemalar) listeler."""
    try:
        import psycopg

        with psycopg.connect(dsn or DEFAULT_ADMIN_DSN, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT schema_name
                    FROM information_schema.schemata
                    WHERE schema_name NOT LIKE 'pg_%'
                      AND schema_name NOT IN ('information_schema', 'public')
                    ORDER BY schema_name;
                    """
                )
                found = [r[0] for r in cur.fetchall()]
                return found or ["lab"]
    except Exception:
        return ["lab"]


def load_dataframes_to_postgres(
    schema_name: str,
    tables: dict[str, pd.DataFrame],
    dsn: str | None = None,
) -> dict[str, Any]:
    """Verilen DataFrame sözlüğünü yeni/hedef PostgreSQL şemasına tablo ve FK olarak yükler."""
    import psycopg
    from psycopg import sql as psql

    safe_schema = sanitize_identifier(schema_name, fallback="ozel_veri")
    if safe_schema in {"pg_catalog", "information_schema", "public"}:
        raise ValueError(f"Sistem şeması üzerine yazılamaz: {safe_schema}")
    if not tables:
        raise ValueError("Yüklenecek en az bir tablo gerekir.")

    fks = detect_foreign_keys(tables)
    summary_tables: list[dict[str, Any]] = []

    with psycopg.connect(dsn or DEFAULT_ADMIN_DSN, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute(psql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(psql.Identifier(safe_schema)))

            # Önce PK sahibi tabloları oluştur
            ordered_names = sorted(
                tables.keys(),
                key=lambda t: sum(1 for fk in fks if fk["from_table"] == t),
            )
            for tname in ordered_names:
                df = tables[tname].copy()
                safe_table = sanitize_identifier(tname)
                cur.execute(
                    psql.SQL("DROP TABLE IF EXISTS {}.{} CASCADE").format(
                        psql.Identifier(safe_schema),
                        psql.Identifier(safe_table),
                    )
                )

                col_defs = []
                for idx, col in enumerate(df.columns):
                    pg_type = infer_pg_type(df[col])
                    suffix = " PRIMARY KEY" if (idx == 0 and col.endswith("_id") and df[col].is_unique) else ""
                    col_defs.append(
                        psql.SQL("{} {}").format(psql.Identifier(col), psql.SQL(pg_type + suffix))
                    )

                cur.execute(
                    psql.SQL("CREATE TABLE {}.{} ({})").format(
                        psql.Identifier(safe_schema),
                        psql.Identifier(safe_table),
                        psql.SQL(", ").join(col_defs),
                    )
                )

                if not df.empty:
                    cols_sql = psql.SQL(", ").join(psql.Identifier(c) for c in df.columns)
                    placeholders = psql.SQL(", ").join(psql.Placeholder() for _ in df.columns)
                    insert_stmt = psql.SQL("INSERT INTO {}.{} ({}) VALUES ({})").format(
                        psql.Identifier(safe_schema),
                        psql.Identifier(safe_table),
                        cols_sql,
                        placeholders,
                    )
                    rows = [
                        tuple(None if pd.isna(v) else (v.item() if hasattr(v, "item") else v) for v in row)
                        for row in df.itertuples(index=False, name=None)
                    ]
                    cur.executemany(insert_stmt, rows)

                summary_tables.append({
                    "table": safe_table,
                    "rows": len(df),
                    "columns": list(df.columns),
                })

            # Tespit edilen Foreign Key kısıtlarını ekle
            applied_fks = []
            for fk in fks:
                cname = sanitize_identifier(f"fk_{fk['from_table']}_{fk['from_column']}")
                try:
                    cur.execute(
                        psql.SQL(
                            "ALTER TABLE {}.{} ADD CONSTRAINT {} FOREIGN KEY ({}) REFERENCES {}.{} ({})"
                        ).format(
                            psql.Identifier(safe_schema),
                            psql.Identifier(fk["from_table"]),
                            psql.Identifier(cname),
                            psql.Identifier(fk["from_column"]),
                            psql.Identifier(safe_schema),
                            psql.Identifier(fk["to_table"]),
                            psql.Identifier(fk["to_column"]),
                        )
                    )
                    applied_fks.append(fk)
                except Exception:
                    pass

            # Salt okunur sqldene_reader rolüne SELECT yetkisi ver
            cur.execute(
                psql.SQL("GRANT USAGE ON SCHEMA {} TO sqldene_reader").format(psql.Identifier(safe_schema))
            )
            cur.execute(
                psql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO sqldene_reader").format(
                    psql.Identifier(safe_schema)
                )
            )
        conn.commit()

    return {
        "schema": safe_schema,
        "tables": summary_tables,
        "foreign_keys": applied_fks,
    }


def load_directory_to_postgres(
    directory: str | Path,
    schema_name: str,
    dsn: str | None = None,
) -> dict[str, Any]:
    """Yerel bir klasördeki tüm CSV/TSV/XLSX/JSON dosyalarını okur ve yeni PostgreSQL şemasına yükler."""
    root = Path(directory)
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Klasör bulunamadı: {root}")

    dfs: dict[str, pd.DataFrame] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".csv", ".tsv", ".xlsx", ".json"}:
            continue
        tname, df = parse_uploaded_file(path.name, path.read_bytes())
        if tname in dfs:
            dfs[tname] = pd.concat([dfs[tname], df], ignore_index=True)
        else:
            dfs[tname] = df

    if not dfs:
        raise ValueError(f"Klasörde yüklenecek CSV/TSV/XLSX/JSON dosyası bulunamadı: {root}")
    return load_dataframes_to_postgres(schema_name=schema_name, tables=dfs, dsn=dsn)


def sync_demo_fixture_to_postgres(dsn: str | None = None) -> dict[str, int]:
    """Gömülü 512 siparişlik DEMO_FIXTURE verisini canlı PostgreSQL lab şemasına yükler."""
    from benchmark import data_factory
    from sqldene import runtime

    target_dsn = dsn or DEFAULT_ADMIN_DSN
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
