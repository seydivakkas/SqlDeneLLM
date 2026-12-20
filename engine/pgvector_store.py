"""PostgreSQL `pgvector` (HNSW) + `pg_trgm` / FTS (`tsvector` + GIN) tabanlı hibrit erişim deposu."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Sequence

import psycopg

from engine.db_pool import get_connection
from engine.retrieval_config import RetrievalConfig, load_retrieval_config
from engine.rrf import fuse_ranks
from sqldene.yapilandirma import ConfigurationError, get_admin_dsn, get_reader_dsn

logger = logging.getLogger(__name__)

MIGRATION_PATH = Path(__file__).resolve().parent.parent / "veritabani" / "migrations" / "001_pgvector_retrieval.sql"


def _vector_literal(vec: Sequence[float]) -> str:
    """Float listesini pgvector metin biçimine (`[0.1,0.2,...]`) çevirir."""
    return "[" + ",".join(f"{float(v):.6f}" for v in vec) + "]"


def apply_migration(dsn: str | None = None) -> None:
    """`001_pgvector_retrieval.sql` şemasını ve HNSW/GIN indekslerini PostgreSQL'e uygular."""
    sql_text = MIGRATION_PATH.read_text(encoding="utf-8")
    target_dsn = get_admin_dsn(dsn)
    with get_connection(target_dsn, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute(sql_text)
        conn.commit()


def is_pgvector_available(dsn: str | None = None) -> bool:
    """`rag_index.documents` tablosunun erişilebilir olup olmadığını hızlıca denetler."""
    try:
        target_dsn = get_reader_dsn(dsn)
        with get_connection(target_dsn, connect_timeout=1) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'rag_index' AND table_name = 'documents'
                    LIMIT 1;
                    """
                )
                return cur.fetchone() is not None
    except (ConfigurationError, psycopg.Error, OSError) as exc:
        logger.debug("pgvector deposu erişilemiyor: %s", exc)
        return False


def upsert_documents(
    schema_name: str,
    doc_type: str,
    docs: Sequence[dict[str, Any]],
    embeddings: Sequence[Sequence[float] | None],
    *,
    dsn: str | None = None,
) -> int:
    """Katalog/kural/KPI/few-shot belgelerini ve vektörlerini `rag_index.documents` tablosuna upsert eder."""
    if not docs:
        return 0
    target_dsn = get_admin_dsn(dsn)
    rows: list[tuple[Any, ...]] = []
    for idx, doc in enumerate(docs):
        emb = embeddings[idx] if idx < len(embeddings) else None
        emb_lit = _vector_literal(emb) if emb else None
        doc_key = str(doc.get("doc_key") or doc.get("id") or f"{doc.get('table', '')}.{doc.get('column', idx)}")
        title = str(doc.get("title") or doc.get("name") or doc.get("question") or doc_key)
        search_text = str(doc.get("search_text") or doc.get("text") or title)
        meta = {k: v for k, v in doc.items() if k not in {"search_text", "embedding"}}
        rows.append((schema_name, doc_type, doc_key, title, search_text, json.dumps(meta, ensure_ascii=False), emb_lit))

    upsert_sql = """
        INSERT INTO rag_index.documents
            (schema_name, doc_type, doc_key, title, search_text, metadata, embedding, updated_at)
        VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s::vector, NOW())
        ON CONFLICT (schema_name, doc_type, doc_key)
        DO UPDATE SET
            title = EXCLUDED.title,
            search_text = EXCLUDED.search_text,
            metadata = EXCLUDED.metadata,
            embedding = COALESCE(EXCLUDED.embedding, rag_index.documents.embedding),
            updated_at = NOW();
    """
    with get_connection(target_dsn, connect_timeout=5) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.executemany(upsert_sql, rows)
        conn.commit()
    return len(rows)


def search_vector_sql(
    schema_name: str,
    doc_type: str,
    query_embedding: Sequence[float],
    *,
    top_k: int = 20,
    dsn: str | None = None,
) -> list[dict[str, Any]]:
    """pgvector HNSW (`<=>` cosine mesafesi) ile en yakın belgeleri SQL'de sıralar."""
    target_dsn = get_reader_dsn(dsn)
    vec_lit = _vector_literal(query_embedding)
    sql = """
        SELECT
            doc_key,
            metadata,
            1.0 - (embedding <=> %s::vector) AS vec_score
        FROM rag_index.documents
        WHERE schema_name = %s
          AND doc_type = %s
          AND embedding IS NOT NULL
        ORDER BY embedding <=> %s::vector ASC
        LIMIT %s;
    """
    with get_connection(target_dsn, connect_timeout=2) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(sql, (vec_lit, schema_name, doc_type, vec_lit, int(top_k)))
            rows = cur.fetchall()
    out: list[dict[str, Any]] = []
    for rank, (doc_key, meta, vec_score) in enumerate(rows, start=1):
        base = dict(meta) if isinstance(meta, dict) else {}
        base["doc_key"] = str(doc_key)
        base["vector"] = round(float(vec_score or 0.0), 4)
        base["vector_rank"] = rank
        base["backend"] = "pgvector"
        out.append(base)
    return out


def search_lexical_sql(
    schema_name: str,
    doc_type: str,
    query_text: str,
    *,
    top_k: int = 20,
    dsn: str | None = None,
) -> list[dict[str, Any]]:
    """PostgreSQL FTS (`tsvector` + GIN) ve `pg_trgm` benzerliği ile leksikal sıralama yapar."""
    target_dsn = get_reader_dsn(dsn)
    sql = """
        SELECT
            doc_key,
            metadata,
            (
                ts_rank_cd(tsv, plainto_tsquery('simple', %s))
                + similarity(search_text, %s)
            ) AS lex_score
        FROM rag_index.documents
        WHERE schema_name = %s
          AND doc_type = %s
          AND (
              tsv @@ plainto_tsquery('simple', %s)
              OR search_text %% %s
          )
        ORDER BY lex_score DESC
        LIMIT %s;
    """
    with get_connection(target_dsn, connect_timeout=2) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(sql, (query_text, query_text, schema_name, doc_type, query_text, query_text, int(top_k)))
            rows = cur.fetchall()
    out: list[dict[str, Any]] = []
    for rank, (doc_key, meta, lex_score) in enumerate(rows, start=1):
        base = dict(meta) if isinstance(meta, dict) else {}
        base["doc_key"] = str(doc_key)
        base["bm25"] = round(float(lex_score or 0.0), 4)
        base["lexical_rank"] = rank
        base["backend"] = "pgvector"
        out.append(base)
    return out


def search_hybrid_sql(
    schema_name: str,
    doc_type: str,
    query_text: str,
    query_embedding: Sequence[float] | None,
    *,
    top_k: int = 10,
    cfg: RetrievalConfig | None = None,
    dsn: str | None = None,
) -> list[dict[str, Any]]:
    """PostgreSQL pgvector + FTS/trigram sonuçlarını saf sıra-tabanlı RRF ile birleştirir."""
    conf = cfg or load_retrieval_config()
    fetch_k = max(20, int(top_k) * 3)
    lex_hits = search_lexical_sql(schema_name, doc_type, query_text, top_k=fetch_k, dsn=dsn)
    vec_hits = (
        search_vector_sql(schema_name, doc_type, query_embedding, top_k=fetch_k, dsn=dsn)
        if query_embedding is not None
        else []
    )

    by_key: dict[str, dict[str, Any]] = {}
    for h in lex_hits:
        by_key[h["doc_key"]] = dict(h)
    for h in vec_hits:
        existing = by_key.get(h["doc_key"])
        if existing is None:
            by_key[h["doc_key"]] = dict(h)
        else:
            existing["vector"] = h["vector"]
            existing["vector_rank"] = h["vector_rank"]

    fused = fuse_ranks(
        channels={
            "lexical": [h["doc_key"] for h in lex_hits],
            "vector": [h["doc_key"] for h in vec_hits],
        },
        weights={
            "lexical": conf.lexical_weight,
            "vector": conf.vector_weight,
        },
        k=conf.rrf_k,
    )
    results: list[dict[str, Any]] = []
    for doc_key, rrf_score, ranks in fused[:top_k]:
        item = dict(by_key[doc_key])
        item["rrf"] = rrf_score
        item["ranks"] = ranks
        item.setdefault("bm25", 0.0)
        item.setdefault("vector", 0.0)
        item["backend"] = "pgvector"
        results.append(item)
    return results
