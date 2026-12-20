"""Faz 6 — Gerçek PostgreSQL 16 (pgvector) entegrasyon testleri ve sahte DB yasağı koruması."""

from __future__ import annotations

import ast
from pathlib import Path
import time

import pandas as pd
import psycopg
from psycopg import sql as psql
import pytest

from engine import pgvector_store
from engine.retrieval_config import RetrievalConfig
from sqldene import calisma_zamani as runtime
from sqldene.veri_yukleme import yukleyici as loader

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.unit
def test_no_fake_db_connection_or_cursor_mocks_in_tests() -> None:
    """`tests/` altında veritabanı davranışını taklit eden sahte bağlantı/imleç sınıfı kalmamalıdır."""
    forbidden = {"_FakeConn", "_FakeCur", "_FakeCursor", "_CopyConn", "_CopyCur", "_FailConn", "_FailCur", "_Conn", "_Cur"}
    found: list[str] = []
    for py_file in sorted((ROOT / "tests").rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name in forbidden:
                found.append(f"{py_file.name}:{node.lineno} -> class {node.name}")
    assert found == [], f"Sahte DB mock sınıfları tespit edildi: {found}"


@pytest.mark.integration
def test_pg16_savepoint_partial_fk_rollback(pg_admin_dsn: str, isolated_schema: str) -> None:
    """SAVEPOINT ile bozuk FK geri alınmalı, geçerli FK uygulanmalı ve tablolar sağlam kalmalıdır."""
    df_parent = pd.DataFrame({"musteri_id": [1, 2], "ad": ["Ali", "Ayşe"]})
    df_child = pd.DataFrame({"siparis_id": [10, 11], "musteri_id": [1, 2], "bozuk_ref": [999, 888]})
    fks = [
        {"from_table": "siparisler", "from_column": "bozuk_ref", "to_table": "musteriler", "to_column": "musteri_id"},
        {"from_table": "siparisler", "from_column": "musteri_id", "to_table": "musteriler", "to_column": "musteri_id"},
    ]
    res = loader.load_dataframes_to_postgres(
        isolated_schema,
        {"musteriler": df_parent, "siparisler": df_child},
        dsn=pg_admin_dsn,
        approved_fks=fks,
        load_mode="yenile",
    )
    assert res["integrity_ok"] is False
    assert len(res["failed_fks"]) == 1
    assert res["failed_fks"][0]["fk"]["from_column"] == "bozuk_ref"
    assert len(res["foreign_keys"]) == 1
    assert res["foreign_keys"][0]["from_column"] == "musteri_id"


@pytest.mark.integration
def test_pg16_load_mode_yeni_and_idempotency(pg_admin_dsn: str, isolated_schema: str) -> None:
    """`load_mode='yeni'` mevcut tabloyu ezmemeli; `yenile` idempotent şekilde tekrar yüklenebilmelidir."""
    df = pd.DataFrame({"id": [1, 2], "ad": ["A", "B"]})
    res1 = loader.load_dataframes_to_postgres(isolated_schema, {"urunler": df}, dsn=pg_admin_dsn, load_mode="yeni")
    assert res1["tables"][0]["rows"] == 2

    with pytest.raises(ValueError, match="yeni"):
        loader.load_dataframes_to_postgres(isolated_schema, {"urunler": df}, dsn=pg_admin_dsn, load_mode="yeni")

    res2 = loader.load_dataframes_to_postgres(isolated_schema, {"urunler": df}, dsn=pg_admin_dsn, load_mode="yenile")
    assert res2["tables"][0]["rows"] == 2


@pytest.mark.integration
def test_pg16_type_mismatch_and_constraint_errors(pg_conn: psycopg.Connection, isolated_schema: str) -> None:
    """Tip uyumsuzluğu ve NOT NULL/CHECK kısıt ihlallerinde PostgreSQL hatası fırlatılmalı ve rollback temiz çalışmalıdır."""
    with pg_conn.cursor() as cur:
        cur.execute(
            psql.SQL("CREATE TABLE {}.strict_tbl (id INT PRIMARY KEY, tutar INT NOT NULL CHECK (tutar >= 0))").format(
                psql.Identifier(isolated_schema)
            )
        )
        pg_conn.commit()

        with pytest.raises(psycopg.DataError):
            with pg_conn.transaction():
                cur.execute(
                    psql.SQL("INSERT INTO {}.strict_tbl (id, tutar) VALUES (1, %s)").format(psql.Identifier(isolated_schema)),
                    ("metin_degil_sayi",),
                )

        with pytest.raises(psycopg.errors.NotNullViolation):
            with pg_conn.transaction():
                cur.execute(
                    psql.SQL("INSERT INTO {}.strict_tbl (id, tutar) VALUES (1, NULL)").format(psql.Identifier(isolated_schema))
                )

        # SAVEPOINT rollback sonrası bağlantı temiz kalmalı
        cur.execute(
            psql.SQL("INSERT INTO {}.strict_tbl (id, tutar) VALUES (1, 100)").format(psql.Identifier(isolated_schema))
        )
        cur.execute(psql.SQL("SELECT tutar FROM {}.strict_tbl WHERE id = 1").format(psql.Identifier(isolated_schema)))
        row = cur.fetchone()
        assert row is not None and row[0] == 100


@pytest.mark.integration
def test_pg16_statement_timeout_cancels_slow_query(pg_conn: psycopg.Connection) -> None:
    """`statement_timeout` aşıldığında PostgreSQL sorguyu gerçekten kesmeli ve sonraki sorgu temiz çalışmalıdır."""
    with pg_conn.cursor() as cur:
        with pytest.raises(psycopg.errors.QueryCanceled):
            with pg_conn.transaction():
                cur.execute("SET LOCAL statement_timeout = '100ms';")
                cur.execute("SELECT pg_sleep(1.0);")

        cur.execute("SELECT 42;")
        row = cur.fetchone()
        assert row is not None and row[0] == 42


@pytest.mark.integration
def test_pg16_reader_role_readonly_and_cross_schema_isolation(
    pg_admin_dsn: str,
    pg_reader_dsn: str,
    reader_conn: psycopg.Connection,
    isolated_schema: str,
) -> None:
    """Salt-okunur rol DDL/DML çalıştıramamalı ve yetkisiz şemaya erişememelidir."""
    with psycopg.connect(pg_admin_dsn, autocommit=True) as admin_conn:
        with admin_conn.cursor() as cur:
            cur.execute(
                psql.SQL("CREATE TABLE {}.gizli (id INT PRIMARY KEY, veri TEXT)").format(psql.Identifier(isolated_schema))
            )
            cur.execute(
                psql.SQL("INSERT INTO {}.gizli VALUES (1, 'gizli_kayit')").format(psql.Identifier(isolated_schema))
            )

    with reader_conn.cursor() as cur:
        # 1. Çapraz şema izolasyonu (GRANT verilmediği için reddedilmeli)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with reader_conn.transaction():
                cur.execute(psql.SQL("SELECT * FROM {}.gizli").format(psql.Identifier(isolated_schema)))

        # 2. DDL / DML engeli
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with reader_conn.transaction():
                cur.execute("CREATE TABLE lab.yetkisiz_tablo (id INT);")

    # 3. `execute()` hata maskelemesi yapmamalı (demo yedeğine düşmemeli)
    v_ok = runtime.validate_sql("SELECT COUNT(*) FROM lab.orders;")
    res = runtime.execute(v_ok, dsn=pg_reader_dsn, allow_demo=False)
    assert res["source"] == "POSTGRESQL"


@pytest.mark.integration
def test_pg16_copy_50k_rows_and_explain_cost_check(
    pg_admin_dsn: str,
    pg_reader_dsn: str,
    isolated_schema: str,
) -> None:
    """50.000+ satır `COPY ... FROM STDIN` ile gerçek PG16'ya yüklenmeli ve EXPLAIN çalışmalıdır."""
    row_count = 50_000
    df_big = pd.DataFrame({
        "id": range(1, row_count + 1),
        "city": ["İstanbul", "Ankara", "İzmir", "Bursa", "Trabzon"] * (row_count // 5),
        "amount": [100.5, 200.0, 50.25, 310.0, 15.0] * (row_count // 5),
    })
    t0 = time.perf_counter()
    res = loader.load_dataframes_to_postgres(
        isolated_schema,
        {"satislar": df_big},
        dsn=pg_admin_dsn,
        load_mode="yenile",
    )
    elapsed = time.perf_counter() - t0
    assert res["tables"][0]["rows"] == row_count
    assert elapsed < 30.0

    cat = runtime.live_catalog(dsn=pg_reader_dsn, schema=isolated_schema)
    v_sql = runtime.validate_sql(f"SELECT COUNT(*) FROM {isolated_schema}.satislar;", catalog_data=cat)
    exp_res = runtime.explain_cost_check(v_sql, dsn=pg_reader_dsn, max_cost=1_000_000.0)
    assert exp_res["checked"] is True
    assert exp_res["ok"] is True


@pytest.mark.integration
def test_pg16_pgvector_hybrid_rrf_search(pg_admin_dsn: str, pg_reader_dsn: str, isolated_schema: str) -> None:
    """Gerçek PG16 üzerinde `pgvector` HNSW + FTS/trigram hibrit arama çalışmalıdır."""
    pgvector_store.apply_migration(dsn=pg_admin_dsn)
    docs = [
        {"doc_key": "orders.order_date", "table": "orders", "column": "order_date", "search_text": "siparis tarihi order_date"},
        {"doc_key": "order_items.net_amount", "table": "order_items", "column": "net_amount", "search_text": "ciro net tutar satis geliri"},
    ]
    vec_a = [1.0] + [0.0] * 383
    vec_b = [0.0, 1.0] + [0.0] * 382
    written = pgvector_store.upsert_documents(isolated_schema, "column", docs, [vec_a, vec_b], dsn=pg_admin_dsn)
    assert written == 2

    hits = pgvector_store.search_hybrid_sql(
        schema_name=isolated_schema,
        doc_type="column",
        query_text="ciro net tutar",
        query_embedding=vec_b,
        top_k=2,
        cfg=RetrievalConfig(rrf_k=60),
        dsn=pg_reader_dsn,
    )
    assert hits
    assert hits[0]["doc_key"] == "order_items.net_amount"
    assert hits[0]["backend"] == "pgvector"
