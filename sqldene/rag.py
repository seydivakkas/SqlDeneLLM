"""RAG motoru: Schema Linking, Hybrid Retrieval (BM25 + E5/Trigram + RRF), FK Graph ve Few-Shot."""

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path
from typing import Any

from sqldene import fk_graph, knowledge, profiles, temporal

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_E5_DIR = ROOT_DIR / "models" / "multilingual-e5-small"
_SHARED_HYBRID: "Hybrid | None" = None


def get_hybrid(force_demo: bool = False) -> "Hybrid":
    """Yerel E5 modelini her sorguda diskten yüklememek için paylaşımlı Hybrid örneği döndürür."""
    global _SHARED_HYBRID
    if force_demo:
        return Hybrid(force_demo=True)
    if _SHARED_HYBRID is None:
        _SHARED_HYBRID = Hybrid(force_demo=False)
    return _SHARED_HYBRID


def catalog(live: dict[str, Any] | None = None) -> dict[str, Any]:
    """Zenginleştirilmiş veritabanı kataloğunu getirir; özel şemalarda izole profil sözlüğünü uygular."""
    if live and (live.get("is_custom_schema") or live.get("schema", "lab") != "lab"):
        schema_name = live.get("schema", "custom")
        prof = profiles.ensure_profile_from_catalog(schema_name, live)
        tables = json_copy_tables(live.get("tables", {}), prof)
        return {
            "schema": schema_name,
            "tables": tables,
            "foreign_keys": live.get("foreign_keys", []),
            "business_rules": live.get("business_rules") or prof.get("business_rules", []),
            "few_shots": prof.get("few_shots", []),
            "is_custom_schema": True,
            "is_live": live.get("is_live", True),
        }

    enriched = knowledge.enrich_catalog()
    if not live:
        return enriched

    live_tables = live.get("tables", {})
    for tname, tinfo in live_tables.items():
        if tname not in enriched["tables"]:
            enriched["tables"][tname] = tinfo
        else:
            cols = enriched["tables"][tname].setdefault("columns", {})
            for cname, cinfo in tinfo.get("columns", {}).items():
                if cname not in cols:
                    cols[cname] = cinfo
                elif cinfo.get("type"):
                    cols[cname]["type"] = cinfo["type"]

    if live.get("foreign_keys"):
        enriched["foreign_keys"] = live["foreign_keys"]
    # Canlıdan gelen sütun örnek değerlerini (samples) koru
    for tname, tinfo in live.get("tables", {}).items():
        if tname in enriched["tables"]:
            for cname, cinfo in tinfo.get("columns", {}).items():
                if cname in enriched["tables"][tname].get("columns", {}) and cinfo.get("samples"):
                    enriched["tables"][tname]["columns"][cname]["samples"] = cinfo["samples"][:3]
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
        out[tname] = {
            "description": t_descs.get(tname, tinfo.get("description", "")),
            "columns": cols,
        }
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
        self._cache: dict[str, Any] = {}
        self._hits = 0
        self._misses = 0
        self._model = None
        self.backend = "trigram_demo"

        if not force_demo and self.model_dir.exists() and self.model_dir.is_dir():
            try:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(str(self.model_dir), local_files_only=True)
                self.backend = "e5_local"
            except Exception:
                self._model = None
                self.backend = "trigram_demo"

    def _cached(self, text: str, is_query: bool = False) -> Any:
        key = f"{'q' if is_query else 'd'}:{text}"
        if key in self._cache:
            self._hits += 1
            return self._cache[key]
        self._misses += 1
        if self._model is not None:
            prefix = "query: " if is_query else "passage: "
            vec = self._model.encode(prefix + text, normalize_embeddings=True).tolist()
        else:
            vec = grams(text)
        self._cache[key] = vec
        return vec

    def scores(self, query: str, docs: list[dict[str, Any]], rrf_k: int = 60) -> list[dict[str, Any]]:
        """Her belge için BM25, vektör benzerliği ve RRF füzyon skorunu hesaplar."""
        if not docs:
            return []
        q_toks = tokens(query)
        d_toks = [tokens(d.get("search_text", d.get("text", ""))) for d in docs]
        lex_scores = bm25(q_toks, d_toks)

        q_vec = self._cached(query, is_query=True)
        vec_scores = [
            cosine(q_vec, self._cached(d.get("search_text", d.get("text", "")), is_query=False))
            for d in docs
        ]

        lex_order = sorted(range(len(docs)), key=lambda i: (-lex_scores[i], i))
        vec_order = sorted(range(len(docs)), key=lambda i: (-vec_scores[i], i))
        lex_rank = {idx: r + 1 for r, idx in enumerate(lex_order)}
        vec_rank = {idx: r + 1 for r, idx in enumerate(vec_order)}

        scored: list[dict[str, Any]] = []
        for idx, doc in enumerate(docs):
            rrf = 1.0 / (rrf_k + lex_rank[idx]) + 1.0 / (rrf_k + vec_rank[idx])
            scored.append({
                **doc,
                "bm25": round(lex_scores[idx], 4),
                "vector": round(vec_scores[idx], 4),
                "rrf": round(rrf, 6),
                "backend": self.backend,
            })
        return sorted(scored, key=lambda x: (-x["rrf"], -x["bm25"], -x["vector"]))

    def rank(self, query: str, docs: list[dict[str, Any]], top_k: int = 5) -> list[dict[str, Any]]:
        """Belgeleri RRF skoruna göre sıralar ve en iyi top_k kaydı döndürür."""
        return self.scores(query, docs)[:top_k]

    def cache_info(self) -> dict[str, Any]:
        """Önbellek kullanım istatistiklerini döndürür."""
        return {
            "backend": self.backend,
            "size": len(self._cache),
            "hits": self._hits,
            "misses": self._misses,
        }

    def clear_cache(self) -> None:
        """Embedding / vektör önbelleğini temizler."""
        self._cache.clear()
        self._hits = 0
        self._misses = 0


def graph_expand(selected_tables: list[str], fks: list[dict[str, str]]) -> dict[str, Any]:
    """Seçilen tablolar için gerekli ara tabloları ve JOIN yollarını FK Graph üzerinden tamamlar."""
    return fk_graph.connection_plan(selected_tables, fks)


def _table_from_target(target: str, known_tables: set[str]) -> list[str]:
    found: list[str] = []
    for t in known_tables:
        if t in target:
            found.append(t)
    return found


def retrieve(
    question: str,
    live_schema: dict[str, Any] | None = None,
    top_k_cols: int = 8,
    top_k_rules: int = 3,
    top_k_shots: int = 3,
    hybrid: Hybrid | None = None,
    mode: str = "E1",
    memo_answer: str | None = None,
) -> dict[str, Any]:
    """7 adımlı RAG sürecini çalıştırır ve Context Builder 2.0 üzerinden bağlam üretir."""
    from sqldene import context

    cat = catalog(live_schema)
    is_custom = bool(cat.get("is_custom_schema") or cat.get("schema", "lab") != "lab")
    engine = hybrid if hybrid is not None else get_hybrid()
    known_tables = set(cat.get("tables", {}).keys())

    # 1. Türkçe kavram eşleştirmesi + Göreli Tarih Çözümleme
    links = [] if is_custom else knowledge.query_links(question)
    expanded_q = question if is_custom else knowledge.expand_query(question)
    temporal_hints = temporal.resolve_temporal(question)

    seed_tables: list[str] = []
    for lnk in links:
        for t in _table_from_target(lnk["target"], known_tables):
            if t not in seed_tables:
                seed_tables.append(t)

    # Özel şemalarda soru içinde geçen tablo/sütun isimlerini seed olarak yakala
    if is_custom:
        q_norm = knowledge.normalized(question)
        for tname, tinfo in cat.get("tables", {}).items():
            if tname.lower() in q_norm and tname not in seed_tables:
                seed_tables.append(tname)
            for cname in tinfo.get("columns", {}).keys():
                if cname.lower() in q_norm and tname not in seed_tables:
                    seed_tables.append(tname)

    # 2. İlgili sütunları Hybrid Retrieval ile bul
    col_docs: list[dict[str, Any]] = []
    for tname, tinfo in cat.get("tables", {}).items():
        for cname, cinfo in tinfo.get("columns", {}).items():
            sample_str = " ".join(str(s) for s in cinfo.get("samples", [])[:3])
            col_docs.append({
                "table": tname,
                "column": cname,
                "type": cinfo.get("type", "TEXT"),
                "description": cinfo.get("description", ""),
                "search_text": f"{tname} {cname} {tinfo.get('description', '')} {cinfo.get('description', '')} {sample_str}",
            })
    ranked_cols = engine.rank(expanded_q, col_docs, top_k=top_k_cols)

    # 3. Dinamik Şema Budama: Yalnızca soruyla en ilişkili tabloları seç
    selected_tables = list(seed_tables)
    for col in ranked_cols[:4]:
        if col["table"] not in selected_tables:
            selected_tables.append(col["table"])
    if not selected_tables:
        selected_tables = list(cat.get("tables", {}).keys())[:2]

    # 4. Foreign Key Graph ile gerekli ara bağlantı tablolarını tamamla
    join_plan = graph_expand(selected_tables, cat.get("foreign_keys", []))
    final_tables = list(dict.fromkeys(selected_tables + join_plan.get("tables", [])))

    # 5. En fazla 3 ilgili iş kuralını seç (özel şema ise profil kurallarından)
    rule_docs = [
        {
            **r,
            "search_text": f"{r.get('title', '')} {r.get('rule', '')} {' '.join(r.get('tables', []))}",
        }
        for r in cat.get("business_rules", [])
    ]
    selected_rules = engine.rank(expanded_q, rule_docs, top_k=top_k_rules) if rule_docs else []

    # 6. En fazla 3 ilgili SQL örneğini seç (özel şemada kendi profil few-shot'ları kullanılır)
    q_norm = knowledge.normalized(question)
    source_shots = cat.get("few_shots", []) if is_custom else knowledge.few_shots()
    shot_docs = [
        {
            **fs,
            "search_text": f"{fs.get('question', '')} {' '.join(fs.get('tags', []))} {' '.join(fs.get('tables', []))}",
        }
        for fs in source_shots
        if knowledge.normalized(fs.get("question", "")) != q_norm
    ]
    selected_shots = engine.rank(expanded_q, shot_docs, top_k=top_k_shots) if shot_docs else []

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
        mode=mode,
        memo_answer=memo_answer,
    )
    ctx["rag_backend"] = engine.backend
    return ctx
