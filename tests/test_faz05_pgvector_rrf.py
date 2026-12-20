"""Faz 5 — pgvector + pg_trgm/FTS, saf sıra-tabanlı RRF ve ablation doğrulama testleri."""

from __future__ import annotations

from pathlib import Path

from engine import pgvector_store
from engine.retrieval_config import load_retrieval_config
from engine.rrf import fuse_ranks, rank_from_scores
from scripts import eval_retrieval
from sqldene import rag_motoru as rag

ROOT = Path(__file__).resolve().parent.parent


def test_rag_motoru_has_no_magic_scoring_constants() -> None:
    """`rag_motoru.py` içinde açıklamasız magic ağırlık/eşik sabiti kalmamış olmalıdır."""
    src = (ROOT / "sqldene" / "rag_motoru.py").read_text(encoding="utf-8")
    forbidden = ("0.025 * g_sc", "0.03 * g_sc", "0.02 * g_sc", "* 20.0", ">= 0.68", ">= 0.03")
    for token in forbidden:
        assert token not in src, f"Açıklamasız magic scoring sabiti tespit edildi: {token}"


def test_retrieval_config_yaml_and_env_overrides(monkeypatch) -> None:
    """`config/retrieval.yaml` yüklenmeli, varsayılan graf kapalı olmalı ve env override çalışmalıdır."""
    monkeypatch.delenv("SQLDENE_RRF_K", raising=False)
    monkeypatch.delenv("SQLDENE_GRAPH_RAG_DEFAULT", raising=False)
    cfg = load_retrieval_config()
    assert cfg.rrf_k == 60
    assert cfg.graph_enabled_default is False
    assert cfg.vector_dim == 384

    monkeypatch.setenv("SQLDENE_RRF_K", "45")
    monkeypatch.setenv("SQLDENE_GRAPH_RAG_DEFAULT", "true")
    cfg2 = load_retrieval_config()
    assert cfg2.rrf_k == 45
    assert cfg2.graph_enabled_default is True


def test_pure_rank_rrf_is_completely_scale_invariant() -> None:
    """Ham skorlar 1000x veya 0.0001x ölçeklense bile saf rank-tabanlı RRF birebir aynı sonucu üretmelidir."""
    docs = ["d1", "d2", "d3", "d4"]
    lex_raw = {"d1": 12.5, "d2": 8.0, "d3": 2.0, "d4": 0.0}
    vec_raw = {"d1": 0.72, "d2": 0.91, "d3": 0.65, "d4": 0.10}
    graph_raw = {"d1": 0.0004, "d2": 0.0012, "d3": 0.0001, "d4": 0.0}

    fused_a = fuse_ranks(
        channels={
            "lexical": rank_from_scores(docs, lex_raw),
            "vector": rank_from_scores(docs, vec_raw),
            "graph": rank_from_scores(docs, graph_raw),
        },
        weights={"lexical": 1.0, "vector": 1.0, "graph": 0.5},
        k=60,
        all_doc_ids=docs,
    )
    fused_b = fuse_ranks(
        channels={
            "lexical": rank_from_scores(docs, {k: v * 1000.0 for k, v in lex_raw.items()}),
            "vector": rank_from_scores(docs, {k: v * 0.001 for k, v in vec_raw.items()}),
            "graph": rank_from_scores(docs, {k: v * 1_000_000.0 for k, v in graph_raw.items()}),
        },
        weights={"lexical": 1.0, "vector": 1.0, "graph": 0.5},
        k=60,
        all_doc_ids=docs,
    )
    assert fused_a == fused_b
    # d2: lex rank 2 (1/62), vec rank 1 (1/61), graph rank 1 (0.5/61) -> en yüksek skor
    assert fused_a[0][0] == "d2"
    expected_d2 = round(1.0 / 62.0 + 1.0 / 61.0 + 0.5 / 61.0, 6)
    assert fused_a[0][1] == expected_d2


def test_pgvector_migration_sql_contract() -> None:
    """Migration HNSW + tsvector GIN + pg_trgm GIN içermelidir (canlı pgvector sorgusu PG16 integration'da)."""
    mig_sql = pgvector_store.MIGRATION_PATH.read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS vector" in mig_sql
    assert "CREATE EXTENSION IF NOT EXISTS pg_trgm" in mig_sql
    assert "USING hnsw (embedding vector_cosine_ops)" in mig_sql
    assert "USING gin (tsv)" in mig_sql
    assert "USING gin (search_text gin_trgm_ops)" in mig_sql
    assert pgvector_store._vector_literal([0.5, -0.25]) == "[0.500000,-0.250000]"


def test_eval_retrieval_ir_metrics_and_graph_default_off() -> None:
    """IR metrikleri doğru hesaplanmalı ve varsayılan `retrieve()` çağrısında graf kapalı olmalıdır."""
    ranked = ["a", "b", "c", "d"]
    rel = {"b", "d"}
    assert eval_retrieval.recall_at_k(ranked, rel, 2) == 0.5
    assert eval_retrieval.recall_at_k(ranked, rel, 4) == 1.0
    assert eval_retrieval.mrr_score(ranked, rel) == 0.5
    assert 0.0 < eval_retrieval.ndcg_at_k(ranked, rel, 4) <= 1.0

    cat = rag.catalog()
    ctx = rag.retrieve("Müşteri sayısı kaç?", live_schema=cat, hybrid=rag.Hybrid(force_demo=True), mode="E1")
    assert ctx["graph_rag"]["enabled"] is False
