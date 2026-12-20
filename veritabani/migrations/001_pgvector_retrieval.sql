-- Faz 5: PostgreSQL pgvector (HNSW) + pg_trgm / FTS (tsvector + GIN) hibrit erişim indeksi
-- Gereksinim: PostgreSQL 16 + pgvector + pg_trgm eklentileri

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE SCHEMA IF NOT EXISTS rag_index;

CREATE TABLE IF NOT EXISTS rag_index.documents (
    id BIGSERIAL PRIMARY KEY,
    schema_name TEXT NOT NULL,
    doc_type TEXT NOT NULL CHECK (doc_type IN ('column', 'rule', 'kpi', 'few_shot')),
    doc_key TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    search_text TEXT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    tsv tsvector GENERATED ALWAYS AS (to_tsvector('simple', coalesce(search_text, ''))) STORED,
    embedding vector(384),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (schema_name, doc_type, doc_key)
);

-- Şema + belge türü ön filtrelemesi
CREATE INDEX IF NOT EXISTS idx_rag_docs_schema_type
    ON rag_index.documents (schema_name, doc_type);

-- Vektör araması için HNSW (cosine distance) indeksi
CREATE INDEX IF NOT EXISTS idx_rag_docs_embedding_hnsw
    ON rag_index.documents
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- Leksikal FTS (tsvector) GIN indeksi
CREATE INDEX IF NOT EXISTS idx_rag_docs_tsv_gin
    ON rag_index.documents
    USING gin (tsv);

-- Türkçe kısmi/yazım hatası toleranslı trigram (pg_trgm) GIN indeksi
CREATE INDEX IF NOT EXISTS idx_rag_docs_trgm_gin
    ON rag_index.documents
    USING gin (search_text gin_trgm_ops);
