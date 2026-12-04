"""RAG motoru: Schema Linking, Hybrid Retrieval (BM25 + E5/Trigram + RRF), FK Graph ve Few-Shot."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from sqldene import bilgi_grafi as kg, iliski_grafi as fk_graph, bilgi_tabani as knowledge, profiller as profiles, zaman_cozumleyici as temporal

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_E5_DIR = ROOT_DIR / "models" / "multilingual-e5-small"
_SHARED_HYBRID: "Hybrid | None" = None


MAX_CACHE_SIZE = 4096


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
    """Yerel E5 modelini her sorguda diskten yüklememek için paylaşımlı Hybrid örneği döndürür."""
    global _SHARED_HYBRID
    if force_demo:
        return Hybrid(force_demo=True)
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

    def _cached(self, text: str, is_query: bool = False, namespace: str = "") -> Any:
        ns = namespace or "default"
        key = f"{ns}:{'q' if is_query else 'd'}:{text}"
        if key in self._cache:
            self._hits += 1
            return self._cache[key]
        self._misses += 1
        if self._model is not None:
            prefix = "query: " if is_query else "passage: "
            vec = self._model.encode(prefix + text, normalize_embeddings=True).tolist()
        else:
            vec = grams(text)
        if len(self._cache) >= MAX_CACHE_SIZE:
            oldest_key = next(iter(self._cache))
            del self._cache[oldest_key]
        self._cache[key] = vec
        return vec

    def scores(
        self,
        query: str,
        docs: list[dict[str, Any]],
        rrf_k: int = 60,
        namespace: str = "",
    ) -> list[dict[str, Any]]:
        """Her belge için BM25, vektör benzerliği ve RRF füzyon skorunu hesaplar."""
        if not docs:
            return []
        q_toks = tokens(query)
        d_toks = [tokens(d.get("search_text", d.get("text", ""))) for d in docs]
        lex_scores = bm25(q_toks, d_toks)

        q_vec = self._cached(query, is_query=True, namespace=namespace)
        vec_scores = [
            cosine(q_vec, self._cached(d.get("search_text", d.get("text", "")), is_query=False, namespace=namespace))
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

    def rank(
        self,
        query: str,
        docs: list[dict[str, Any]],
        top_k: int = 5,
        namespace: str = "",
    ) -> list[dict[str, Any]]:
        """Belgeleri RRF skoruna göre sıralar ve en iyi top_k kaydı döndürür."""
        return self.scores(query, docs, namespace=namespace)[:top_k]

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

    def clear_namespace(self, namespace: str) -> int:
        """Belirli bir şema/ad alanı için önbellekteki vektörleri temizler."""
        ns = namespace or "default"
        prefix = f"{ns}:"
        token = f":{ns}:"
        keys = [k for k in self._cache if k.startswith(prefix) or token in k]
        for k in keys:
            del self._cache[k]
        return len(keys)


_GRAPH_CACHE: dict[str, kg.BilgiGrafi] = {}


def invalidate_schema_cache(schema_name: str) -> int:
    """Paylaşımlı Hybrid ve Bilgi Grafı önbelleklerindeki ilgili şema girişlerini anında temizler."""
    ns = schema_name or "default"
    g_keys = [k for k in _GRAPH_CACHE if k == ns or k.startswith(f"{ns}:")]
    for gk in g_keys:
        del _GRAPH_CACHE[gk]
    if _SHARED_HYBRID is None:
        return len(g_keys)
    return _SHARED_HYBRID.clear_namespace(schema_name) + len(g_keys)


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
    use_graph_rag: bool = True,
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
    ranked_cols = engine.rank(expanded_q, col_docs, top_k=top_k_cols, namespace=schema_name)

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

    # 4b. Graph RAG: Çok-tipli Bilgi Grafı üzerinden PPR yayılımı ile bağlı kural/KPI/örnek skorları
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
    if use_graph_rag:
        g_key = f"{schema_name}:{ns_id}"
        graph_obj = _GRAPH_CACHE.get(g_key)
        if graph_obj is None:
            graph_obj = kg.graf_olustur(cat, synonyms=syn_items, few_shots=source_shots)
            if len(_GRAPH_CACHE) >= 32:
                del _GRAPH_CACHE[next(iter(_GRAPH_CACHE))]
            _GRAPH_CACHE[g_key] = graph_obj

        seed_weights: dict[str, float] = {}
        for stbl in seed_tables:
            seed_weights[f"table:{stbl}"] = seed_weights.get(f"table:{stbl}", 0.0) + 1.0
        for col in ranked_cols[:6]:
            ck = f"column:{col['table']}.{col['column']}"
            seed_weights[ck] = seed_weights.get(ck, 0.0) + max(0.25, float(col.get("rrf", 0.02)) * 20.0)
        for lnk in links[:6]:
            sk = f"synonym:{str(lnk.get('phrase', '')).strip().lower()}"
            if sk in graph_obj.nodes:
                seed_weights[sk] = seed_weights.get(sk, 0.0) + 0.7
        if not seed_weights:
            for ftbl in final_tables[:3]:
                seed_weights[f"table:{ftbl}"] = 0.8

        yayilim_out = graph_obj.yayilim(seed_weights)
        graph_res = {"enabled": True, **yayilim_out}

    # 5. En fazla 3 ilgili iş kuralını seç (özel şema ise profil kurallarından + Graph RAG skoru)
    rule_docs = [
        {
            **r,
            "search_text": f"{r.get('title', '')} {r.get('rule', '')} {' '.join(r.get('tables', []))}",
        }
        for r in cat.get("business_rules", [])
    ]
    if rule_docs:
        scored_rules = engine.scores(expanded_q, rule_docs, namespace=schema_name)
        r_map = graph_res.get("rule_scores") or {}
        if graph_res.get("enabled") and r_map:
            for r in scored_rules:
                g_sc = float(r_map.get(str(r.get("id", "")), 0.0))
                r["graph_score"] = round(g_sc, 5)
                r["rrf"] = round(float(r.get("rrf", 0.0)) + 0.025 * g_sc, 6)
            scored_rules.sort(key=lambda x: (-x["rrf"], -x["bm25"], -x["vector"]))
        selected_rules = scored_rules[:top_k_rules]
    else:
        selected_rules = []

    # 5b. Onaylı Semantik KPI'ları Hybrid Retrieval + Graph RAG ile seç ve ilgili tabloları garantiye al
    approved_kpis = [k for k in cat.get("kpis", []) if k.get("approved")]
    kpi_docs = [
        {
            **k,
            "search_text": f"{k.get('name', '')} {' '.join(k.get('synonyms', []))} {k.get('description', '')} {' '.join(k.get('tables', []))}",
        }
        for k in approved_kpis
    ]
    if kpi_docs:
        scored_kpis = engine.scores(expanded_q, kpi_docs, namespace=schema_name)
        k_map = graph_res.get("kpi_scores") or {}
        if graph_res.get("enabled") and k_map:
            for k in scored_kpis:
                kid = str(k.get("id") or k.get("name") or "")
                g_sc = float(k_map.get(kid, 0.0))
                k["graph_score"] = round(g_sc, 5)
                k["rrf"] = round(float(k.get("rrf", 0.0)) + 0.03 * g_sc, 6)
            scored_kpis.sort(key=lambda x: (-x["rrf"], -x["bm25"], -x["vector"]))
        selected_kpis = [
            k for k in scored_kpis
            if k.get("bm25", 0) > 0 or k.get("vector", 0) >= 0.68 or k.get("graph_score", 0) >= 0.03
        ][:3]
    else:
        selected_kpis = []
    kpi_added = False
    for kpi in selected_kpis:
        for kt in kpi.get("tables", []):
            if kt in known_tables and kt not in final_tables:
                final_tables.append(kt)
                kpi_added = True
    if kpi_added:
        join_plan = graph_expand(final_tables, cat.get("foreign_keys", []))
        final_tables = list(dict.fromkeys(final_tables + join_plan.get("tables", [])))

    # 6. RAG-04: Yalnızca AKTIF (veya yaşam döngüsü alanı olmayan yerleşik) örnekleri seç
    shot_docs = [
        {
            **fs,
            "search_text": f"{fs.get('question', '')} {fs.get('sql', '')} {' '.join(fs.get('tags', []))} {' '.join(fs.get('tables', []))}",
        }
        for fs in source_shots
        if knowledge.normalized(fs.get("question", "")) != q_norm
    ]
    if shot_docs:
        scored_shots = engine.scores(expanded_q, shot_docs, namespace=ns_id)
        f_map = graph_res.get("fewshot_scores") or {}
        if graph_res.get("enabled") and f_map:
            for fs in scored_shots:
                g_sc = float(f_map.get(str(fs.get("id", "")), 0.0))
                fs["graph_score"] = round(g_sc, 5)
                fs["rrf"] = round(float(fs.get("rrf", 0.0)) + 0.02 * g_sc, 6)
            scored_shots.sort(key=lambda x: (-x["rrf"], -x["bm25"], -x["vector"]))
        selected_shots = scored_shots[:top_k_shots]
    else:
        selected_shots = []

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
    ctx["rag_backend"] = engine.backend
    ctx["gercek_e5_mi"] = engine.backend == "e5_local"
    ctx["e5_uyari"] = (
        "" if engine.backend == "e5_local"
        else "Yerel E5 modeli yüklü değil; trigram demo sıralaması kullanılıyor."
    )
    ctx["sema_kimligi"] = ns_id
    ctx["graph_rag"] = graph_res
    return ctx
