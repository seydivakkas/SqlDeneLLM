"""RAG motoru: Schema Linking, Hybrid Retrieval (BM25 + E5/Trigram + RRF), FK Graph ve Few-Shot."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, OrderedDict
from pathlib import Path
import threading
from typing import Any

from engine import pgvector_store
from engine.retrieval_config import RetrievalConfig, load_retrieval_config
from engine.rrf import fuse_ranks, rank_from_scores
from sqldene import bilgi_grafi as kg, iliski_grafi as fk_graph, bilgi_tabani as knowledge, profiller as profiles, zaman_cozumleyici as temporal

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_E5_DIR = ROOT_DIR / "models" / "multilingual-e5-small"
_HYBRID_LOCK = threading.RLock()
_SHARED_HYBRID: "Hybrid | None" = None


MAX_CACHE_SIZE = 4096
MAX_GRAPH_CACHE_SIZE = 32


def sema_kimligi_uret(
    catalog_data: dict[str, Any] | None,
    connection_id: str = "local",
    profile_version: str = "v1",
) -> str:
    """Bağlantı + şema adı + tablo/sütun parmak izi + profil sürümünden izole kimlik üretir."""
    cat = catalog_data or {}
    schema_name = str(cat.get("schema") or "lab")
    tables = cat.get("tables") or {}
    fp_src = json.dumps(
        {t: sorted((ti.get("columns") or {}).keys()) for t, ti in sorted(tables.items())},
        ensure_ascii=False,
        sort_keys=True,
    )
    fp = hashlib.sha256(fp_src.encode("utf-8")).hexdigest()[:8]
    return f"{connection_id}:{schema_name}:{fp}:{profile_version}"


def get_hybrid(force_demo: bool = False) -> "Hybrid":
    """Yerel E5 modelini her sorguda diskten yüklememek için thread-safe paylaşımlı Hybrid örneği döndürür."""
    global _SHARED_HYBRID
    if force_demo:
        return Hybrid(force_demo=True)
    if _SHARED_HYBRID is None:
        with _HYBRID_LOCK:
            if _SHARED_HYBRID is None:
                _SHARED_HYBRID = Hybrid(force_demo=False)
    return _SHARED_HYBRID


def catalog(live: dict[str, Any] | None = None) -> dict[str, Any]:
    """Zenginleştirilmiş veritabanı kataloğunu getirir; özel şemalarda izole profil ve sanal FK çıkarımını uygular."""
    if live and (live.get("is_custom_schema") or live.get("schema", "lab") != "lab"):
        schema_name = live.get("schema", "custom")
        raw_tables = live.get("tables", {})
        effective_fks = fk_graph.infer_virtual_fks(raw_tables, live.get("foreign_keys", []))
        enriched_live = {**live, "tables": raw_tables, "foreign_keys": effective_fks}
        prof = profiles.ensure_profile_from_catalog(schema_name, enriched_live)
        tables = json_copy_tables(raw_tables, prof)
        out = {
            "schema": schema_name,
            "tables": tables,
            "foreign_keys": effective_fks,
            "synonyms": prof.get("synonyms", []),
            "business_rules": prof.get("business_rules") or live.get("business_rules", []),
            "few_shots": prof.get("few_shots", []),
            "kpis": prof.get("kpis") or live.get("kpis", []),
            "is_custom_schema": True,
            "is_live": live.get("is_live", True),
        }
        if live.get("allowed_schemas"):
            out["allowed_schemas"] = list(live["allowed_schemas"])
        if live.get("cross_relations"):
            out["cross_relations"] = list(live["cross_relations"])
        if live.get("cross_warning"):
            out["cross_warning"] = live["cross_warning"]
        return out

    enriched = knowledge.enrich_catalog()
    enriched["kpis"] = profiles.load_profile("lab").get("kpis", [])
    if not live:
        return enriched

    live_tables = live.get("tables", {})
    for tname, tinfo in live_tables.items():
        if tname not in enriched["tables"]:
            enriched["tables"][tname] = tinfo
        else:
            if tinfo.get("primary_keys"):
                enriched["tables"][tname]["primary_keys"] = list(tinfo["primary_keys"])
            cols = enriched["tables"][tname].setdefault("columns", {})
            for cname, cinfo in tinfo.get("columns", {}).items():
                if cname not in cols:
                    cols[cname] = cinfo
                elif cinfo.get("type"):
                    cols[cname]["type"] = cinfo["type"]

    if live.get("foreign_keys"):
        enriched["foreign_keys"] = live["foreign_keys"]
    enriched["foreign_keys"] = fk_graph.infer_virtual_fks(
        enriched.get("tables", {}),
        enriched.get("foreign_keys", []),
    )
    # Canlıdan gelen sütun örnek değerlerini (samples) koru
    for tname, tinfo in live.get("tables", {}).items():
        if tname in enriched["tables"]:
            if tinfo.get("schema"):
                enriched["tables"][tname]["schema"] = tinfo["schema"]
            for cname, cinfo in tinfo.get("columns", {}).items():
                if cname in enriched["tables"][tname].get("columns", {}) and cinfo.get("samples"):
                    enriched["tables"][tname]["columns"][cname]["samples"] = cinfo["samples"][:3]
    if live.get("allowed_schemas"):
        enriched["allowed_schemas"] = list(live["allowed_schemas"])
    if live.get("cross_relations"):
        enriched["cross_relations"] = list(live["cross_relations"])
    if live.get("cross_warning"):
        enriched["cross_warning"] = live["cross_warning"]
    return enriched


def json_copy_tables(live_tables: dict[str, Any], prof: dict[str, Any]) -> dict[str, Any]:
    """Özel şema tablolarına izole profildeki tablo ve sütun açıklamalarını ekler."""
    out: dict[str, Any] = {}
    t_descs = prof.get("table_descriptions", {})
    c_descs = prof.get("column_descriptions", {})
    for tname, tinfo in live_tables.items():
        cols: dict[str, Any] = {}
        for cname, cinfo in tinfo.get("columns", {}).items():
            cols[cname] = {
                "type": cinfo.get("type", "TEXT"),
                "description": c_descs.get(tname, {}).get(cname, cinfo.get("description", "")),
                "samples": list(cinfo.get("samples", []))[:3],
            }
        entry = {
            "description": t_descs.get(tname, tinfo.get("description", "")),
            "primary_keys": list(tinfo.get("primary_keys", [])),
            "columns": cols,
        }
        if tinfo.get("schema"):
            entry["schema"] = tinfo["schema"]
        out[tname] = entry
    return out


def tokens(text: str) -> list[str]:
    """Türkçe metni normalize edilmiş ve eklerinden arındırılmış token listesine ayırır."""
    norm = knowledge.normalized(text)
    if not norm:
        return []
    out: list[str] = []
    for tok in norm.split():
        out.append(tok)
        stem = knowledge.stem_tr(tok)
        if stem != tok:
            out.append(stem)
    return out


def grams(text: str) -> dict[str, float]:
    """Metni üç karakterlik (trigram) frekans vektörüne dönüştürür."""
    norm = knowledge.normalized(text)
    counts: Counter[str] = Counter()
    for word in norm.split():
        padded = f"^{word}$"
        if len(padded) < 3:
            counts[padded] += 1
        else:
            for i in range(len(padded) - 2):
                counts[padded[i : i + 3]] += 1
    return dict(counts)


def cosine(vec_a: dict[str, float] | list[float], vec_b: dict[str, float] | list[float]) -> float:
    """İki vektör (trigram sözlüğü veya yoğun float liste) arasındaki kosinüs benzerliğini hesaplar."""
    if isinstance(vec_a, dict) and isinstance(vec_b, dict):
        if not vec_a or not vec_b:
            return 0.0
        dot = sum(val * vec_b.get(k, 0.0) for k, val in vec_a.items())
        norm_a = math.sqrt(sum(v * v for v in vec_a.values()))
        norm_b = math.sqrt(sum(v * v for v in vec_b.values()))
        return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0

    if not vec_a or not vec_b:
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0


def bm25(
    query_tokens: list[str],
    docs_tokens: list[list[str]],
    k1: float = 1.5,
    b: float = 0.75,
) -> list[float]:
    """Belgeler için BM25 kelime eşleşme skorlarını hesaplar."""
    n_docs = len(docs_tokens)
    if n_docs == 0:
        return []
    avg_dl = sum(len(d) for d in docs_tokens) / max(1, n_docs)
    q_unique = list(dict.fromkeys(query_tokens))
    df: Counter[str] = Counter()
    for doc in docs_tokens:
        for tok in set(doc):
            df[tok] += 1

    scores: list[float] = []
    for doc in docs_tokens:
        dl = len(doc)
        tf_map = Counter(doc)
        score = 0.0
        for term in q_unique:
            tf = tf_map.get(term, 0)
            if tf == 0:
                continue
            n_q = df.get(term, 0)
            idf = math.log(1.0 + (n_docs - n_q + 0.5) / (n_q + 0.5))
            denom = tf + k1 * (1.0 - b + b * (dl / max(1.0, avg_dl)))
            score += idf * (tf * (k1 + 1.0)) / max(1e-9, denom)
        scores.append(score)
    return scores


class Hybrid:
    """BM25, yerel E5 (veya demo modunda karakter trigram) ve RRF birleştirme motoru."""

    def __init__(self, model_dir: str | Path | None = None, force_demo: bool = False) -> None:
        self.model_dir = Path(model_dir) if model_dir is not None else DEFAULT_E5_DIR
        self._cache_lock = threading.RLock()
        self._cache: OrderedDict[str, Any] = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._model = None
        self.backend = "trigram_demo"

        if not force_demo and self.model_dir.exists() and self.model_dir.is_dir():
            try:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(str(self.model_dir), local_files_only=True)
                self.backend = "e5_local"
            except (ImportError, OSError, RuntimeError, ValueError):
                self._model = None
                self.backend = "trigram_demo"

    def _cached(self, text: str, is_query: bool = False, namespace: str = "") -> Any:
        ns = namespace or "default"
        key = f"{ns}:{'q' if is_query else 'd'}:{text}"
        with self._cache_lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                self._hits += 1
                return self._cache[key]
            self._misses += 1
        if self._model is not None:
            prefix = "query: " if is_query else "passage: "
            vec = self._model.encode(prefix + text, normalize_embeddings=True).tolist()
        else:
            vec = grams(text)
        with self._cache_lock:
            self._cache[key] = vec
            self._cache.move_to_end(key)
            while len(self._cache) > MAX_CACHE_SIZE:
                self._cache.popitem(last=False)
        return vec

    def encode_query(self, text: str) -> list[float] | None:
        """Yerel E5 modeli yüklüyse pgvector sorgusu için 384 boyutlu sorgu vektörü döndürür."""
        if self._model is None:
            return None
        vec = self._cached(text, is_query=True, namespace="pgv_q")
        return list(vec) if isinstance(vec, list) else None

    def scores(
        self,
        query: str,
        docs: list[dict[str, Any]],
        rrf_k: int | None = None,
        namespace: str = "",
        *,
        cfg: RetrievalConfig | None = None,
        graph_scores: dict[str, float] | None = None,
        doc_id_key: str = "id",
    ) -> list[dict[str, Any]]:
        """Bellek içi (test/çevrimdışı) hibrit motor: BM25, vektör ve isteğe bağlı graf kanallarını saf sıra-tabanlı RRF ile birleştirir."""
        if not docs:
            return []
        conf = cfg or load_retrieval_config()
        k_val = conf.rrf_k if rrf_k is None else int(rrf_k)

        q_toks = tokens(query)
        d_toks = [tokens(d.get("search_text", d.get("text", ""))) for d in docs]
        lex_scores = bm25(q_toks, d_toks)

        q_vec = self._cached(query, is_query=True, namespace=namespace)
        vec_scores = [
            cosine(q_vec, self._cached(d.get("search_text", d.get("text", "")), is_query=False, namespace=namespace))
            for d in docs
        ]

        doc_ids = [str(idx) for idx in range(len(docs))]
        lex_map = {str(i): float(lex_scores[i]) for i in range(len(docs))}
        vec_map = {str(i): float(vec_scores[i]) for i in range(len(docs))}
        channels: dict[str, list[str]] = {
            "lexical": rank_from_scores(doc_ids, lex_map),
            "vector": rank_from_scores(doc_ids, vec_map),
        }
        weights: dict[str, float] = {
            "lexical": conf.lexical_weight,
            "vector": conf.vector_weight,
        }
        g_by_idx: dict[str, float] = {}
        if graph_scores:
            for i, d in enumerate(docs):
                raw_id = str(d.get(doc_id_key) or d.get("name") or "")
                g_by_idx[str(i)] = float(graph_scores.get(raw_id, 0.0))
            channels["graph"] = rank_from_scores(doc_ids, g_by_idx)
            weights["graph"] = conf.graph_weight

        fused = fuse_ranks(channels=channels, weights=weights, k=k_val, all_doc_ids=doc_ids)
        scored: list[dict[str, Any]] = []
        for did, rrf_val, ranks in fused:
            idx = int(did)
            item: dict[str, Any] = {
                **docs[idx],
                "bm25": round(lex_scores[idx], 4),
                "vector": round(vec_scores[idx], 4),
                "rrf": rrf_val,
                "ranks": ranks,
                "backend": self.backend,
            }
            if graph_scores is not None:
                item["graph_score"] = round(g_by_idx.get(did, 0.0), 5)
            scored.append(item)
        return scored

    def rank(
        self,
        query: str,
        docs: list[dict[str, Any]],
        top_k: int = 5,
        namespace: str = "",
        *,
        cfg: RetrievalConfig | None = None,
    ) -> list[dict[str, Any]]:
        """Belgeleri saf RRF skoruna göre sıralar ve en iyi top_k kaydı döndürür."""
        return self.scores(query, docs, namespace=namespace, cfg=cfg)[:top_k]

    def cache_info(self) -> dict[str, Any]:
        """Önbellek kullanım istatistiklerini döndürür."""
        with self._cache_lock:
            return {
                "backend": self.backend,
                "size": len(self._cache),
                "hits": self._hits,
                "misses": self._misses,
            }

    def clear_cache(self) -> None:
        """Embedding / vektör önbelleğini temizler."""
        with self._cache_lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0

    def clear_namespace(self, namespace: str) -> int:
        """Belirli bir şema/ad alanı için önbellekteki vektörleri temizler."""
        ns = namespace or "default"
        prefix = f"{ns}:"
        token = f":{ns}:"
        with self._cache_lock:
            keys = [k for k in self._cache if k.startswith(prefix) or token in k]
            for k in keys:
                self._cache.pop(k, None)
            return len(keys)


_GRAPH_CACHE_LOCK = threading.RLock()
_GRAPH_CACHE: OrderedDict[str, kg.BilgiGrafi] = OrderedDict()


def _get_or_build_graph(
    g_key: str,
    cat: dict[str, Any],
    syn_items: list[dict[str, Any]],
    source_shots: list[dict[str, Any]],
) -> kg.BilgiGrafi:
    """Thread-safe LRU Bilgi Grafı önbelleğinden graf getirir veya oluşturup saklar."""
    with _GRAPH_CACHE_LOCK:
        cached = _GRAPH_CACHE.get(g_key)
        if cached is not None:
            _GRAPH_CACHE.move_to_end(g_key)
            return cached
    graph_obj = kg.graf_olustur(cat, synonyms=syn_items, few_shots=source_shots)
    with _GRAPH_CACHE_LOCK:
        _GRAPH_CACHE[g_key] = graph_obj
        _GRAPH_CACHE.move_to_end(g_key)
        while len(_GRAPH_CACHE) > MAX_GRAPH_CACHE_SIZE:
            _GRAPH_CACHE.popitem(last=False)
    return graph_obj


def invalidate_schema_cache(schema_name: str) -> int:
    """Paylaşımlı Hybrid ve Bilgi Grafı önbelleklerindeki ilgili şema girişlerini thread-safe temizler."""
    ns = schema_name or "default"
    with _GRAPH_CACHE_LOCK:
        g_keys = [k for k in _GRAPH_CACHE if k == ns or k.startswith(f"{ns}:")]
        for gk in g_keys:
            _GRAPH_CACHE.pop(gk, None)
        removed_graphs = len(g_keys)
    hybrid_ref = _SHARED_HYBRID
    if hybrid_ref is None:
        return removed_graphs
    return hybrid_ref.clear_namespace(schema_name) + removed_graphs


def graph_expand(selected_tables: list[str], fks: list[dict[str, str]]) -> dict[str, Any]:
    """Seçilen tablolar için gerekli ara tabloları ve JOIN yollarını FK Graph üzerinden tamamlar."""
    return fk_graph.connection_plan(selected_tables, fks)


def _table_from_target(target: str, known_tables: set[str]) -> list[str]:
    found: list[str] = []
    for t in known_tables:
        if re.search(rf"\b{re.escape(t)}\b", target):
            found.append(t)
    return found


def sample_questions_for_catalog(catalog_data: dict[str, Any] | None = None) -> list[str]:
    """Seçili veritabanı şeması için otomatik örnek Türkçe sorgu listesi üretir."""
    cat = catalog_data or {}
    schema_name = cat.get("schema", "lab")
    is_custom = bool(cat.get("is_custom_schema") or schema_name != "lab")
    if not is_custom:
        return [
            "2026-04 döneminde ciroya göre ilk 3 müşteriyi göster.",
            "Şehirlere göre tamamlanan sipariş cirosunu azalan sırada göster.",
            "Geçen ay en çok satan ilk 3 ürün hangileri?",
            "Müşteri sayısını göster.",
            "Müşteri kayıtlarını sil.",
        ]

    shots = list(cat.get("few_shots") or [])
    if not shots and cat.get("tables"):
        shots = profiles.synthesize_few_shots(schema_name, cat)
    questions = [str(s["question"]) for s in shots if s.get("question")][:4]
    first_table = next(iter((cat.get("tables") or {}).keys()), "tablo")
    if not questions:
        questions.append(f"{schema_name}.{first_table} tablosundaki kayıt özetini göster.")
    questions.append(f"{first_table} kayıtlarını sil.")
    return questions


def _rank_candidates(
    *,
    query: str,
    docs: list[dict[str, Any]],
    doc_type: str,
    schema_name: str,
    namespace: str,
    engine: Hybrid,
    cfg: RetrievalConfig,
    use_pgvector: bool,
    dsn: str | None = None,
    graph_scores: dict[str, float] | None = None,
    doc_id_key: str = "id",
    top_k: int = 10,
) -> list[dict[str, Any]]:
    """Ana yolda PostgreSQL `pgvector` + FTS/trigram, test/çevrimdışı ortamda bellek içi saf RRF çalıştırır."""
    if not docs:
        return []
    if use_pgvector:
        q_emb = engine.encode_query(query)
        sql_hits = pgvector_store.search_hybrid_sql(
            schema_name=schema_name,
            doc_type=doc_type,
            query_text=query,
            query_embedding=q_emb,
            top_k=max(top_k, 10),
            cfg=cfg,
            dsn=dsn,
        )
        if sql_hits:
            if not graph_scores:
                return sql_hits[:top_k]
            hit_ids = [str(i) for i in range(len(sql_hits))]
            lex_ids = [str(i) for i, h in enumerate(sql_hits) if h.get("lexical_rank")]
            vec_ids = [str(i) for i, h in enumerate(sql_hits) if h.get("vector_rank")]
            lex_ids.sort(key=lambda i: int(sql_hits[int(i)]["lexical_rank"]))
            vec_ids.sort(key=lambda i: int(sql_hits[int(i)]["vector_rank"]))
            g_map = {str(i): float(graph_scores.get(str(sql_hits[i].get(doc_id_key) or sql_hits[i].get("doc_key") or ""), 0.0)) for i in range(len(sql_hits))}
            fused = fuse_ranks(
                channels={"lexical": lex_ids, "vector": vec_ids, "graph": rank_from_scores(hit_ids, g_map)},
                weights={"lexical": cfg.lexical_weight, "vector": cfg.vector_weight, "graph": cfg.graph_weight},
                k=cfg.rrf_k,
                all_doc_ids=hit_ids,
            )
            out: list[dict[str, Any]] = []
            for did, rrf_val, ranks in fused[:top_k]:
                item = dict(sql_hits[int(did)])
                item["rrf"] = rrf_val
                item["ranks"] = ranks
                item["graph_score"] = round(g_map.get(did, 0.0), 5)
                out.append(item)
            return out
    return engine.scores(
        query,
        docs,
        namespace=namespace,
        cfg=cfg,
        graph_scores=graph_scores,
        doc_id_key=doc_id_key,
    )[:top_k]


def retrieve(
    question: str,
    live_schema: dict[str, Any] | None = None,
    top_k_cols: int = 8,
    top_k_rules: int = 3,
    top_k_shots: int = 3,
    hybrid: Hybrid | None = None,
    mode: str = "E1",
    memo_answer: str | None = None,
    value_matches: list[dict[str, Any]] | None = None,
    conversation_history: list[dict[str, Any]] | None = None,
    use_graph_rag: bool | None = None,
    retrieval_cfg: RetrievalConfig | None = None,
    dsn: str | None = None,
) -> dict[str, Any]:
    """7 adımlı dinamik RAG sürecini (RAG-01..RAG-04) çalıştırır ve Context Builder 2.0 üzerinden bağlam üretir."""
    from sqldene import baglam as context

    cat = catalog(live_schema)
    schema_name = cat.get("schema", "lab")
    is_custom = bool(cat.get("is_custom_schema") or schema_name != "lab")
    mode_norm = str(mode or "E1").strip().upper()
    ns_id = sema_kimligi_uret(cat)

    if mode_norm == "E0":
        raw_tables = list((cat.get("tables") or {}).keys())
        ctx = context.build_context(
            question=question,
            catalog_data=cat,
            selected_tables=raw_tables,
            seed_tables=[],
            relevant_columns=[],
            join_plan={"tables": [], "edges": [], "ambiguities": []},
            business_rules=[],
            few_shot_examples=[],
            schema_links=[],
            temporal_hints=[],
            value_matches=[],
            semantic_kpis=[],
            conversation_history=[],
            mode="E0",
            memo_answer=None,
        )
        ctx["rag_backend"] = "disabled_e0"
        ctx["gercek_e5_mi"] = False
        ctx["e5_uyari"] = ""
        ctx["sema_kimligi"] = ns_id
        ctx["e0_isolated"] = True
        ctx["graph_rag"] = {"enabled": False}
        return ctx

    engine = hybrid if hybrid is not None else get_hybrid()
    known_tables = set(cat.get("tables", {}).keys())
    v_matches = list(value_matches or [])

    # 1. RAG-01: Her şema için dinamik kavram eşleme (ek kırpma + EN/TR sözlük + örnek değerler)
    syn_items = knowledge.dynamic_synonyms_for_catalog(cat, extra_synonyms=cat.get("synonyms"))
    links = knowledge.query_links(question, items=syn_items)
    expanded_q = knowledge.expand_query(question, items=syn_items)
    if v_matches:
        val_terms = ", ".join(f"{m['table']}.{m['column']}={m['value']}" for m in v_matches[:4])
        expanded_q = f"{expanded_q} | Hücre değerleri: {val_terms}"
    temporal_hints = temporal.resolve_temporal(question)

    seed_tables: list[str] = []
    for lnk in links:
        for t in _table_from_target(lnk["target"], known_tables):
            if t not in seed_tables:
                seed_tables.append(t)
    for vm in v_matches:
        if vm.get("table") in known_tables and vm["table"] not in seed_tables:
            seed_tables.append(vm["table"])

    q_norm = knowledge.normalized(question)
    q_stems = {knowledge.stem_tr(tok) for tok in q_norm.split() if tok}
    for tname, tinfo in cat.get("tables", {}).items():
        t_norm = knowledge.normalized(tname.replace("_", " "))
        if (tname.lower() in q_norm or (t_norm and t_norm in q_norm) or knowledge.stem_tr(tname) in q_stems) and tname not in seed_tables:
            seed_tables.append(tname)
        for cname in tinfo.get("columns", {}).keys():
            c_norm = knowledge.normalized(cname.replace("_", " "))
            if (cname.lower() in q_norm or (len(c_norm) >= 3 and c_norm in q_norm)) and tname not in seed_tables:
                seed_tables.append(tname)

    # 2. RAG-02: İlgili sütunları Hybrid Retrieval (BM25 + E5/Trigram + RRF) ile bul
    fk_cols = {(fk.get("from_table"), fk.get("from_column")) for fk in cat.get("foreign_keys", [])}
    col_docs: list[dict[str, Any]] = []
    for tname, tinfo in cat.get("tables", {}).items():
        pk_set = set(tinfo.get("primary_keys") or [])
        for cname, cinfo in tinfo.get("columns", {}).items():
            sample_str = " ".join(str(s) for s in cinfo.get("samples", [])[:3])
            sem_tags = knowledge.semantic_tags_for_column(tname, cname, cinfo)
            role_hint = "PK primary_key" if cname in pk_set else ("FK foreign_key" if (tname, cname) in fk_cols else "")
            col_docs.append({
                "table": tname,
                "column": cname,
                "type": cinfo.get("type", "TEXT"),
                "description": cinfo.get("description", ""),
                "search_text": f"{tname} {cname} {role_hint} {tinfo.get('description', '')} {cinfo.get('description', '')} {sem_tags} {sample_str}",
            })
    cfg = retrieval_cfg or load_retrieval_config()
    eff_graph = cfg.graph_enabled_default if use_graph_rag is None else bool(use_graph_rag)
    use_pgvector = (
        cfg.backend == "pgvector"
        or (cfg.backend == "auto" and hybrid is None and pgvector_store.is_pgvector_available(dsn=dsn))
    )
    ranked_cols = _rank_candidates(
        query=expanded_q,
        docs=col_docs,
        doc_type="column",
        schema_name=schema_name,
        namespace=schema_name,
        engine=engine,
        cfg=cfg,
        use_pgvector=use_pgvector,
        dsn=dsn,
        top_k=top_k_cols,
    )

    # 3. Dinamik Şema Budama: Yalnızca soruyla en ilişkili tabloları seç
    selected_tables = list(seed_tables)
    for col in ranked_cols[:4]:
        if col["table"] not in selected_tables:
            selected_tables.append(col["table"])
    if not selected_tables:
        selected_tables = list(cat.get("tables", {}).keys())[:2]

    # 4. RAG-03: Foreign Key Graph (BFS) ile gerekli ara bağlantı tablolarını tamamla
    join_plan = graph_expand(selected_tables, cat.get("foreign_keys", []))
    final_tables = list(dict.fromkeys(selected_tables + join_plan.get("tables", [])))

    # 4b. Opsiyonel Graph RAG: Çok-tipli Bilgi Grafı üzerinden rank-normalize PPR yayılımı
    _INACTIVE_STAGES = {"ONERILDI", "GUVENLIK_DOGRULANDI", "CALISTIRMA_DOGRULANDI", "ANLAMSAL_INCELEME", "ONAYLANDI"}
    raw_shots = (
        cat.get("few_shots") or profiles.synthesize_few_shots(schema_name, cat)
        if is_custom
        else knowledge.few_shots()
    )
    source_shots = [
        fs for fs in raw_shots
        if str(fs.get("lifecycle_status") or "AKTIF").upper() not in _INACTIVE_STAGES
    ]
    ns_id = sema_kimligi_uret(cat)
    graph_res: dict[str, Any] = {"enabled": False}
    if eff_graph:
        g_key = f"{schema_name}:{ns_id}"
        graph_obj = _get_or_build_graph(g_key, cat, syn_items, source_shots)

        seed_weights: dict[str, float] = {}
        for stbl in seed_tables:
            seed_weights[f"table:{stbl}"] = seed_weights.get(f"table:{stbl}", 0.0) + cfg.seed_table_weight
        for rank_idx, col in enumerate(ranked_cols[:6], start=1):
            ck = f"column:{col['table']}.{col['column']}"
            rank_w = cfg.seed_column_weight / float(rank_idx)
            seed_weights[ck] = seed_weights.get(ck, 0.0) + rank_w
        for lnk in links[:6]:
            sk = f"synonym:{str(lnk.get('phrase', '')).strip().lower()}"
            if sk in graph_obj.nodes:
                seed_weights[sk] = seed_weights.get(sk, 0.0) + cfg.seed_synonym_weight
        if not seed_weights:
            for ftbl in final_tables[:3]:
                seed_weights[f"table:{ftbl}"] = cfg.seed_fallback_weight

        yayilim_out = graph_obj.yayilim(seed_weights)
        graph_res = {"enabled": True, **yayilim_out}

    # 5. En fazla 3 ilgili iş kuralını saf sıra-tabanlı RRF ile seç
    rule_docs = [
        {
            **r,
            "search_text": f"{r.get('title', '')} {r.get('rule', '')} {' '.join(r.get('tables', []))}",
        }
        for r in cat.get("business_rules", [])
    ]
    r_map = (graph_res.get("rule_scores") or {}) if graph_res.get("enabled") else None
    selected_rules = _rank_candidates(
        query=expanded_q,
        docs=rule_docs,
        doc_type="rule",
        schema_name=schema_name,
        namespace=schema_name,
        engine=engine,
        cfg=cfg,
        use_pgvector=use_pgvector,
        dsn=dsn,
        graph_scores=r_map,
        doc_id_key="id",
        top_k=top_k_rules,
    )

    # 5b. Onaylı Semantik KPI'ları saf sıra-tabanlı RRF ile seç (magic eşik yok, yalnızca rank tabanlı)
    approved_kpis = [k for k in cat.get("kpis", []) if k.get("approved")]
    kpi_docs = [
        {
            **k,
            "search_text": f"{k.get('name', '')} {' '.join(k.get('synonyms', []))} {k.get('description', '')} {' '.join(k.get('tables', []))}",
        }
        for k in approved_kpis
    ]
    k_map = (graph_res.get("kpi_scores") or {}) if graph_res.get("enabled") else None
    scored_kpis = _rank_candidates(
        query=expanded_q,
        docs=kpi_docs,
        doc_type="kpi",
        schema_name=schema_name,
        namespace=schema_name,
        engine=engine,
        cfg=cfg,
        use_pgvector=use_pgvector,
        dsn=dsn,
        graph_scores=k_map,
        doc_id_key="id",
        top_k=max(cfg.kpi_top_k, cfg.kpi_rank_cutoff),
    )
    selected_kpis = [
        k for k in scored_kpis
        if k.get("bm25", 0) > 0
        or int((k.get("ranks") or {}).get("vector", cfg.kpi_rank_cutoff + 1)) <= cfg.kpi_rank_cutoff
        or int((k.get("ranks") or {}).get("graph", cfg.kpi_rank_cutoff + 1)) <= cfg.kpi_rank_cutoff
    ][: cfg.kpi_top_k]
    kpi_added = False
    for kpi in selected_kpis:
        for kt in kpi.get("tables", []):
            if kt in known_tables and kt not in final_tables:
                final_tables.append(kt)
                kpi_added = True
    if kpi_added:
        join_plan = graph_expand(final_tables, cat.get("foreign_keys", []))
        final_tables = list(dict.fromkeys(final_tables + join_plan.get("tables", [])))

    # 6. RAG-04: Yalnızca AKTIF örnekleri saf sıra-tabanlı RRF ile seç
    shot_docs = [
        {
            **fs,
            "search_text": f"{fs.get('question', '')} {fs.get('sql', '')} {' '.join(fs.get('tags', []))} {' '.join(fs.get('tables', []))}",
        }
        for fs in source_shots
        if knowledge.normalized(fs.get("question", "")) != q_norm
    ]
    f_map = (graph_res.get("fewshot_scores") or {}) if graph_res.get("enabled") else None
    selected_shots = _rank_candidates(
        query=expanded_q,
        docs=shot_docs,
        doc_type="few_shot",
        schema_name=schema_name,
        namespace=ns_id,
        engine=engine,
        cfg=cfg,
        use_pgvector=use_pgvector,
        dsn=dsn,
        graph_scores=f_map,
        doc_id_key="id",
        top_k=top_k_shots,
    )

    # 7. Bilgileri context.py (Context Builder 2.0) aracılığıyla bağlam haline getir
    ctx = context.build_context(
        question=question,
        catalog_data=cat,
        selected_tables=final_tables,
        seed_tables=seed_tables,
        relevant_columns=ranked_cols,
        join_plan=join_plan,
        business_rules=selected_rules,
        few_shot_examples=selected_shots,
        schema_links=links,
        temporal_hints=temporal_hints,
        value_matches=v_matches,
        semantic_kpis=selected_kpis,
        conversation_history=conversation_history,
        mode=mode,
        memo_answer=memo_answer,
    )
    ctx["rag_backend"] = "pgvector" if use_pgvector else engine.backend
    ctx["retrieval_config"] = cfg.model_dump()
    ctx["gercek_e5_mi"] = engine.backend == "e5_local"
    ctx["e5_uyari"] = (
        "" if engine.backend == "e5_local"
        else "Yerel E5 modeli yüklü değil; trigram demo sıralaması kullanılıyor."
    )
    ctx["sema_kimligi"] = ns_id
    ctx["graph_rag"] = graph_res
    return ctx
