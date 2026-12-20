"""PostgreSQL yürütme, SQLite salt-okunur sandbox ve EXPLAIN maliyet denetimi."""

from __future__ import annotations

import logging
import os
import re
import sqlite3
import tempfile
import time
from pathlib import Path
from typing import Any

import psycopg
import sqlglot
from psycopg import sql as psql
from sqlglot import exp
from sqlglot.errors import SqlglotError

from core.errors import (
    DatabaseUnavailableError,
    InvalidSQLError,
    ModelUnavailableError,
    QueryExecutionError,
)
from core.models import ValidatedSQL, assert_validated_sql
from engine.catalog import live_catalog
from engine.db_pool import get_connection
from engine.demo_fixture import DEMO_FIXTURE
from engine.llm_client import DEFAULT_MODEL, ask_model
from engine.sql_text import build_create_table_ddl
from engine.validator import validate_sql
from sqldene.yapilandirma import get_reader_dsn

logger = logging.getLogger(__name__)

SQLITE_TIMEOUT_SECONDS = float(os.getenv("SQLDENE_SQLITE_TIMEOUT", "5"))


def _install_sqlite_timeout(conn: sqlite3.Connection, seconds: float | None = None) -> None:
    """SQLite'ta statement_timeout karşılığı: süre aşılırsa sorguyu kesen ilerleme işleyicisi."""
    limit = SQLITE_TIMEOUT_SECONDS if seconds is None else seconds
    deadline = time.monotonic() + max(0.05, limit)
    conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)


def _to_sqlite_sql(pg_sql: str, schema_name: str = "lab") -> str:
    """Demo yedeği için PostgreSQL sorgusunu SQLite uyumlu hale getirir."""
    s = pg_sql
    target_schemas = {sc.lower() for sc in ("lab", "public", schema_name) if sc}
    try:
        stmt = sqlglot.parse_one(pg_sql, read="postgres")
        dbs_to_strip = {
            tbl.db
            for tbl in stmt.find_all(exp.Table)
            if tbl.db and tbl.db.lower() in target_schemas
        }
    except SqlglotError as exc:
        logger.debug("SQLite şema temizliği yedek yola düştü: %s", exc)
        dbs_to_strip = {sc for sc in ("lab", schema_name) if sc}
    for sc in dbs_to_strip:
        s = re.sub(rf"\b{re.escape(sc)}\.", "", s, flags=re.IGNORECASE)
    s = re.sub(r"TO_CHAR\s*\(\s*([^,]+?)\s*,\s*'YYYY-MM'\s*\)", r"strftime('%Y-%m', \1)", s, flags=re.IGNORECASE)
    s = re.sub(r"CAST\s*\(\s*'(\d{4}-\d{2}-\d{2})'\s+AS\s+DATE\s*\)", r"'\1'", s, flags=re.IGNORECASE)
    s = re.sub(r"DATE\s+'(\d{4}-\d{2}-\d{2})'", r"'\1'", s, flags=re.IGNORECASE)
    s = re.sub(r'COLLATE\s+"C"', "COLLATE BINARY", s, flags=re.IGNORECASE)
    return s


def _sqlite_ro_authorizer(
    action: int,
    arg1: str | None,
    arg2: str | None,
    db_name: str | None,
    trigger: str | None,
) -> int:
    """SQLite salt okunur sandbox yetkilendiricisi: SELECT ve READ dışındaki işlemleri reddeder."""
    del arg1, arg2, db_name, trigger
    allowed_actions = {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
    }
    if action in allowed_actions:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def execute_sqlite_ro(sql: ValidatedSQL, db_path: str | Path) -> dict[str, Any]:
    """Var olan bir SQLite dosyasını strict mode=ro URI ile salt okunur açar ve yalnızca ValidatedSQL yürütür."""
    validated = assert_validated_sql(sql, required_dialect="sqlite")

    uri = f"file:{Path(db_path).resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        conn.execute("PRAGMA query_only = ON;")
        conn.set_authorizer(_sqlite_ro_authorizer)
        _install_sqlite_timeout(conn)
        cur = conn.execute(validated.sql)
        try:
            cols = [d[0] for d in cur.description] if cur.description else []
            rows = [list(r) for r in cur.fetchmany(1000)]
        finally:
            cur.close()
        return {
            "status": "NO_DATA" if not rows else "ANSWERED",
            "columns": cols,
            "rows": rows,
            "row_count": len(rows),
            "source": "SQLITE_RO",
        }
    finally:
        conn.close()


def _populate_sqlite_db(conn: sqlite3.Connection, data: dict[str, list[dict[str, Any]]]) -> None:
    conn.executescript(
        """
        CREATE TABLE customers (customer_id INTEGER PRIMARY KEY, customer_name TEXT, city TEXT);
        CREATE TABLE products (product_id INTEGER PRIMARY KEY, product_name TEXT, unit_cost REAL);
        CREATE TABLE orders (order_id INTEGER PRIMARY KEY, customer_id INTEGER, order_date TEXT, status TEXT);
        CREATE TABLE order_items (item_id INTEGER PRIMARY KEY, order_id INTEGER, product_id INTEGER, quantity INTEGER, net_amount REAL);
        """
    )
    conn.executemany("INSERT INTO customers VALUES (:customer_id, :customer_name, :city)", data["customers"])
    conn.executemany("INSERT INTO products VALUES (:product_id, :product_name, :unit_cost)", data["products"])
    conn.executemany("INSERT INTO orders VALUES (:order_id, :customer_id, :order_date, :status)", data["orders"])
    conn.executemany("INSERT INTO order_items VALUES (:item_id, :order_id, :product_id, :quantity, :net_amount)", data["order_items"])
    conn.commit()


def execute_demo_sqlite(
    sql: ValidatedSQL,
    fixture: dict[str, list[dict[str, Any]]] | None = None,
    row_limit: int = 1000,
) -> dict[str, Any]:
    """Gömülü DEMO_FIXTURE üzerinde mode=ro salt okunur SQLite sandbox ile yalnızca ValidatedSQL yürütür."""
    validated = assert_validated_sql(sql)
    t0 = time.perf_counter()
    data = fixture or DEMO_FIXTURE
    limit = max(1, int(row_limit))
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "sandbox.sqlite"
        writer = sqlite3.connect(str(db_file))
        try:
            _populate_sqlite_db(writer, data)
        finally:
            writer.close()

        uri = f"file:{db_file.resolve().as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        try:
            conn.execute("PRAGMA query_only = ON;")
            conn.set_authorizer(_sqlite_ro_authorizer)
            _install_sqlite_timeout(conn)
            sqlite_sql = _to_sqlite_sql(validated.sql)
            cur = conn.execute(sqlite_sql)
            try:
                cols = [d[0] for d in cur.description] if cur.description else []
                fetched = [list(r) for r in cur.fetchmany(limit + 1)]
            finally:
                cur.close()
            truncated = len(fetched) > limit
            rows = fetched[:limit]
            duration_ms = max(0, int((time.perf_counter() - t0) * 1000))
            status = "NO_DATA" if not rows else ("RESULT_TRUNCATED" if truncated else "ANSWERED")
            return {
                "status": status,
                "columns": cols,
                "rows": rows,
                "row_count": len(rows),
                "truncated": truncated,
                "row_limit": limit,
                "duration_ms": duration_ms,
                "source": "DEMO_FIXTURE_RO",
            }
        finally:
            conn.close()


def execute_sqlite_self_heal(
    question: str,
    sql: str,
    db_path: str | Path,
    catalog_data: dict[str, Any] | None = None,
    max_heal_attempts: int = 2,
    model: str | None = None,
    ollama_url: str | None = None,
) -> dict[str, Any]:
    """SQLite OperationalError durumunda hata + CREATE TABLE şemasını modele geri besleyip (<=2) onarır."""
    cat = catalog_data or live_catalog()
    chosen_model = model or DEFAULT_MODEL
    current_sql = sql
    heal_log: list[dict[str, str]] = []

    for attempt in range(max_heal_attempts + 1):
        try:
            validated_sql = validate_sql(current_sql, dialect="sqlite")
        except InvalidSQLError as v_exc:
            return {
                "status": "REJECTED",
                "error": str(v_exc),
                "sql": current_sql,
                "heal_attempts": attempt,
                "heal_log": heal_log,
                "columns": [],
                "rows": [],
                "row_count": 0,
                "source": "SQLITE_RO_GATE",
            }
        try:
            res = execute_sqlite_ro(validated_sql, db_path)
            res["sql"] = current_sql
            res["heal_attempts"] = attempt
            res["heal_log"] = heal_log
            return res
        except sqlite3.OperationalError as exc:
            err_msg = str(exc)
            heal_log.append({"attempt": str(attempt + 1), "sql": current_sql, "error": err_msg})
            if attempt >= max_heal_attempts:
                return {
                    "status": "HEAL_FAILED",
                    "error": err_msg,
                    "sql": current_sql,
                    "heal_attempts": attempt,
                    "heal_log": heal_log,
                    "columns": [],
                    "rows": [],
                    "row_count": 0,
                    "source": "SQLITE_RO",
                }
            ddl = build_create_table_ddl(cat)
            repair_prompt = (
                "Aşağıdaki SQLite sorgusu çalıştırılırken OperationalError oluştu.\n"
                f"Soru: {question}\n"
                f"Hatalı SQL: {current_sql}\n"
                f"Hata Mesajı: {err_msg}\n\n"
                f"İlgili Veritabanı Şeması:\n{ddl}\n\n"
                "Yalnızca düzeltilmiş geçerli tek bir SELECT sorgusu döndür:"
            )
            try:
                current_sql = ask_model(repair_prompt, model=chosen_model, base_url=ollama_url)
            except ModelUnavailableError as m_exc:
                return {
                    "status": "MODEL_UNAVAILABLE",
                    "error": str(m_exc),
                    "sql": current_sql,
                    "heal_attempts": attempt,
                    "heal_log": heal_log,
                    "columns": [],
                    "rows": [],
                    "row_count": 0,
                    "source": "SQLITE_RO",
                }

    return {"status": "HEAL_FAILED", "error": "Bilinmeyen hata", "columns": [], "rows": [], "row_count": 0}


def execute(
    sql: ValidatedSQL,
    dsn: str | None = None,
    allow_demo: bool = False,
    catalog_data: dict[str, Any] | None = None,
    row_limit: int = 1000,
    timeout_ms: int = 5000,
) -> dict[str, Any]:
    """Doğrulanmış `ValidatedSQL` sorgusunu PostgreSQL (salt okunur, 5s timeout, 1000 satır) veya Demo yedeğinde çalıştırır."""
    del catalog_data
    validated = assert_validated_sql(sql, required_dialect="postgres")
    limit = max(1, int(row_limit))
    t_ms = max(100, int(timeout_ms))
    t0 = time.perf_counter()

    target_dsn = get_reader_dsn(dsn)
    try:
        with get_connection(target_dsn, connect_timeout=2) as conn:
            try:
                conn.read_only = True
                with conn.cursor() as cur:
                    cur.execute(psql.SQL("SET LOCAL statement_timeout = {}").format(psql.Literal(f"{t_ms}ms")))
                    cur.execute(psql.SQL(validated.sql))
                    cols = [d.name for d in cur.description] if cur.description else []
                    fetched = [list(r) for r in cur.fetchmany(limit + 1)]
                    truncated = len(fetched) > limit
                    rows = fetched[:limit]
                    duration_ms = max(0, int((time.perf_counter() - t0) * 1000))
                    status = "NO_DATA" if not rows else ("RESULT_TRUNCATED" if truncated else "ANSWERED")
                    return {
                        "status": status,
                        "columns": cols,
                        "rows": rows,
                        "row_count": len(rows),
                        "truncated": truncated,
                        "row_limit": limit,
                        "duration_ms": duration_ms,
                        "source": "POSTGRESQL",
                    }
            except (psycopg.Error, OSError) as exc:
                raise QueryExecutionError(
                    f"PostgreSQL sorgu hatası: {str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__}",
                    sqlstate=getattr(exc, "sqlstate", None),
                ) from exc
    except QueryExecutionError:
        raise
    except (psycopg.Error, OSError) as exc:
        if allow_demo:
            res = execute_demo_sqlite(validated, row_limit=limit)
            res["fallback_reason"] = f"PostgreSQL bağlantısı kurulamadı: {exc}"
            return res
        raise DatabaseUnavailableError(f"PostgreSQL bağlantı hatası: {exc}") from exc


def explain_cost_check(
    sql: ValidatedSQL,
    dsn: str | None = None,
    max_cost: float = 10000.0,
) -> dict[str, Any]:
    """Çalıştırma öncesinde yalnızca `ValidatedSQL` üzerinde fail-closed EXPLAIN (FORMAT JSON) denetimi yapar."""
    validated = assert_validated_sql(sql, required_dialect="postgres")
    target_dsn = get_reader_dsn(dsn)

    try:
        with get_connection(target_dsn, connect_timeout=2) as conn:
            conn.read_only = True
            with conn.cursor() as cur:
                cur.execute("SET LOCAL statement_timeout = '3000ms';")
                cur.execute(psql.SQL("EXPLAIN (FORMAT JSON) {}").format(psql.SQL(validated.sql)))
                row = cur.fetchone()
                raw = row[0] if row else None
                plan_root = raw[0]["Plan"] if isinstance(raw, list) and raw else {}
                total_cost = float(plan_root.get("Total Cost", 0.0))
                plan_rows = int(plan_root.get("Plan Rows", 0))
                node_type = str(plan_root.get("Node Type", "Plan"))
                over_limit = total_cost > max_cost
                ok = not over_limit
                return {
                    "checked": True,
                    "ok": ok,
                    "over_limit": over_limit,
                    "status": "MALIYET_SINIRI_ASILDI" if over_limit else "OK",
                    "total_cost": round(total_cost, 2),
                    "plan_rows": plan_rows,
                    "node_type": node_type,
                    "warning": None if ok else f"Tahmini sorgu maliyeti ({total_cost:.1f}) üst sınırı ({max_cost:.0f}) aşıyor.",
                    "error": None if ok else f"Tahmini sorgu maliyeti ({total_cost:.1f}) üst sınırı ({max_cost:.0f}) aşıyor.",
                }
    except (psycopg.Error, OSError, KeyError, IndexError, TypeError, ValueError) as exc:
        return {
            "checked": False,
            "ok": False,
            "over_limit": False,
            "status": "SORGU_PLANI_BASARISIZ",
            "total_cost": None,
            "plan_rows": None,
            "node_type": None,
            "error": f"EXPLAIN çalıştırılamadı: {exc}",
        }
