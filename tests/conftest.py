"""Paylaşılan pytest fixture'ları: gerçek PostgreSQL 16 bağlantıları ve izole şema temizliği."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import psycopg
from psycopg import sql as psql
import pytest


def _require_pg_in_ci() -> bool:
    return os.getenv("REQUIRE_PG_INTEGRATION", "").strip().lower() in {"1", "true", "yes"} or (
        os.getenv("CI", "").strip().lower() in {"1", "true"}
        and bool(os.getenv("SQLDENE_ADMIN_DSN"))
    )


def _resolve_admin_dsn() -> str | None:
    return (os.getenv("SQLDENE_TEST_ADMIN_DSN") or os.getenv("SQLDENE_ADMIN_DSN") or "").strip() or None


def _resolve_reader_dsn() -> str | None:
    return (os.getenv("SQLDENE_TEST_READER_DSN") or os.getenv("SQLDENE_READER_DSN") or "").strip() or None


def _skip_or_fail_no_pg(reason: str) -> None:
    if _require_pg_in_ci():
        pytest.fail(f"CI ortamında gerçek PostgreSQL 16 zorunludur: {reason}")
    pytest.skip(f"Gerçek PostgreSQL 16 erişilemiyor ({reason}). Başlatmak için: docker compose -f docker-compose.test.yml up -d")


@pytest.fixture(scope="session")
def pg_admin_dsn() -> str:
    dsn = _resolve_admin_dsn()
    if not dsn:
        _skip_or_fail_no_pg("SQLDENE_TEST_ADMIN_DSN / SQLDENE_ADMIN_DSN tanımlı değil")
    assert dsn is not None
    try:
        with psycopg.connect(dsn, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
    except (psycopg.Error, OSError) as exc:
        _skip_or_fail_no_pg(f"bağlantı kurulamadı: {exc}")
    return dsn


@pytest.fixture(scope="session")
def pg_reader_dsn(pg_admin_dsn: str) -> str:
    del pg_admin_dsn
    dsn = _resolve_reader_dsn()
    if not dsn:
        _skip_or_fail_no_pg("SQLDENE_TEST_READER_DSN / SQLDENE_READER_DSN tanımlı değil")
    assert dsn is not None
    try:
        with psycopg.connect(dsn, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
    except (psycopg.Error, OSError) as exc:
        _skip_or_fail_no_pg(f"okuyucu bağlantısı kurulamadı: {exc}")
    return dsn


@pytest.fixture()
def pg_conn(pg_admin_dsn: str) -> Iterator[psycopg.Connection]:
    """Her test için gerçek PostgreSQL 16 admin bağlantısı açar ve test bitiminde rollback + close yapar."""
    conn = psycopg.connect(pg_admin_dsn, connect_timeout=3)
    try:
        yield conn
    finally:
        if not conn.closed:
            conn.rollback()
            conn.close()


@pytest.fixture()
def reader_conn(pg_reader_dsn: str) -> Iterator[psycopg.Connection]:
    """Salt-okunur `sqldene_reader` rolüyle gerçek PostgreSQL 16 bağlantısı açar."""
    conn = psycopg.connect(pg_reader_dsn, connect_timeout=3)
    try:
        yield conn
    finally:
        if not conn.closed:
            conn.rollback()
            conn.close()


@pytest.fixture()
def isolated_schema(pg_admin_dsn: str) -> Iterator[str]:
    """Test başına benzersiz geçici PostgreSQL şeması oluşturur ve bitişte CASCADE ile temizler."""
    schema_name = f"test_pg_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(pg_admin_dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(psql.SQL("CREATE SCHEMA {}").format(psql.Identifier(schema_name)))
    try:
        yield schema_name
    finally:
        with psycopg.connect(pg_admin_dsn, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(psql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(psql.Identifier(schema_name)))
