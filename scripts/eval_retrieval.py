"""Bilgi erişimi (IR) ablasyon ve Recall@k / MRR / NDCG@k ölçüm CLI aracı.

Kullanım:
    python scripts/eval_retrieval.py
    python scripts/eval_retrieval.py --k 5 --output-json outputs/retrieval_ablation.json
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
from typing import Any

import sqlglot
from sqlglot import exp

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.retrieval_config import RetrievalConfig, load_retrieval_config  # noqa: E402
from engine.rrf import fuse_ranks, rank_from_scores  # noqa: E402
from kiyaslama import senaryolar_40 as cases  # noqa: E402
from sqldene import bilgi_grafi as kg, bilgi_tabani as knowledge, rag_motoru as rag  # noqa: E402

MODES: tuple[str, ...] = ("vector-only", "lexical-only", "hybrid-rrf", "hybrid-rrf+graph")


def extract_gold_columns(sql: str, cat: dict[str, Any]) -> set[str]:
    """Gold SQL AST'sinden referans verilen gerçek `table.column` kümesini çıkarır."""
    stmt = sqlglot.parse_one(sql, read="postgres")
    alias_to_table: dict[str, str] = {}
    used_tables: list[str] = []
    known_tables = set((cat.get("tables") or {}).keys())

    for tbl in stmt.find_all(exp.Table):
        tname = tbl.name.lower()
        if tname in known_tables:
            used_tables.append(tname)
            alias_to_table[(tbl.alias or tname).lower()] = tname

    gold_cols: set[str] = set()
    for col in stmt.find_all(exp.Column):
        cname = col.name.lower()
        if cname == "*":
            continue
        q_alias = (col.table or "").lower()
        if q_alias and q_alias in alias_to_table:
            tname = alias_to_table[q_alias]
            if cname in (cat["tables"][tname].get("columns") or {}):
                gold_cols.add(f"{tname}.{cname}")
        else:
            for tname in used_tables:
                if cname in (cat["tables"][tname].get("columns") or {}):
                    gold_cols.add(f"{tname}.{cname}")
    return gold_cols


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 1.0
    hits = len(set(ranked[:k]) & relevant)
    return hits / float(len(relevant))


def mrr_score(ranked: list[str], relevant: set[str]) -> float:
    for idx, item in enumerate(ranked, start=1):
        if item in relevant:
            return 1.0 / float(idx)
    return 0.0


def ndcg_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 1.0
    dcg = sum(
        1.0 / math.log2(idx + 1)
        for idx, item in enumerate(ranked[:k], start=1)
        if item in relevant
    )
    ideal_hits = min(len(relevant), k)
    idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, ideal_hits + 1))
    return dcg / idcg if idcg > 0 else 0.0


def _build_col_docs(cat: dict[str, Any]) -> list[dict[str, Any]]:
    fk_cols = {(fk.get("from_table"), fk.get("from_column")) for fk in cat.get("foreign_keys", [])}
    docs: list[dict[str, Any]] = []
    for tname, tinfo in (cat.get("tables") or {}).items():
        pk_set = set(tinfo.get("primary_keys") or [])
        for cname, cinfo in (tinfo.get("columns") or {}).items():
            sample_str = " ".join(str(s) for s in cinfo.get("samples", [])[:3])
            sem_tags = knowledge.semantic_tags_for_column(tname, cname, cinfo)
            role_hint = "PK primary_key" if cname in pk_set else ("FK foreign_key" if (tname, cname) in fk_cols else "")
            docs.append({
                "id": f"{tname}.{cname}",
                "table": tname,
                "column": cname,
                "search_text": f"{tname} {cname} {role_hint} {tinfo.get('description', '')} {cinfo.get('description', '')} {sem_tags} {sample_str}",
            })
    return docs


def evaluate_modes(
    *,
    modes: tuple[str, ...] = MODES,
    k: int = 5,
    force_demo: bool = True,
    base_cfg: RetrievalConfig | None = None,
) -> dict[str, Any]:
    """Seçilen erişim modlarını 40 Gold SQL üzerinde Recall@k, MRR ve NDCG@k ile kıyaslar."""
    cfg = base_cfg or load_retrieval_config()
    cat = rag.catalog()
    col_docs = _build_col_docs(cat)
    doc_ids = [d["id"] for d in col_docs]
    hybrid = rag.Hybrid(force_demo=force_demo)
    syn_items = knowledge.dynamic_synonyms_for_catalog(cat, extra_synonyms=cat.get("synonyms"))
    graph_obj = kg.graf_olustur(cat, synonyms=syn_items, few_shots=knowledge.few_shots())

    gold_cases = cases.cases()
    results: dict[str, dict[str, Any]] = {}

    for mode in modes:
        rec3_list: list[float] = []
        reck_list: list[float] = []
        mrr_list: list[float] = []
        ndcg_list: list[float] = []

        for item in gold_cases:
            q = item["question"]
            relevant = extract_gold_columns(item["gold_sql"], cat)
            links = knowledge.query_links(q, items=syn_items)
            expanded_q = f"{q} " + " ".join(f"{lnk['phrase']} {lnk['target']}" for lnk in links)

            base_scored = hybrid.scores(expanded_q, col_docs, namespace="eval_ablation", cfg=cfg)
            lex_map = {d["id"]: float(d.get("bm25", 0.0)) for d in base_scored}
            vec_map = {d["id"]: float(d.get("vector", 0.0)) for d in base_scored}

            channels: dict[str, list[str]] = {}
            weights: dict[str, float] = {}
            if mode == "vector-only":
                channels["vector"] = rank_from_scores(doc_ids, vec_map)
                weights["vector"] = 1.0
            elif mode == "lexical-only":
                channels["lexical"] = rank_from_scores(doc_ids, lex_map)
                weights["lexical"] = 1.0
            else:
                channels["lexical"] = rank_from_scores(doc_ids, lex_map)
                channels["vector"] = rank_from_scores(doc_ids, vec_map)
                weights["lexical"] = cfg.lexical_weight
                weights["vector"] = cfg.vector_weight

            if mode == "hybrid-rrf+graph":
                seed_w: dict[str, float] = {}
                for rank_i, did in enumerate(channels["lexical"][:4], start=1):
                    seed_w[f"column:{did}"] = seed_w.get(f"column:{did}", 0.0) + (cfg.seed_column_weight / float(rank_i))
                for lnk in links[:6]:
                    sk = f"synonym:{str(lnk.get('phrase', '')).strip().lower()}"
                    if sk in graph_obj.nodes:
                        seed_w[sk] = seed_w.get(sk, 0.0) + cfg.seed_synonym_weight
                if seed_w:
                    ppr = graph_obj.yayilim(seed_w)
                    col_g = ppr.get("column_scores") or {}
                    g_map = {did: float(col_g.get(did, 0.0)) for did in doc_ids}
                    channels["graph"] = rank_from_scores(doc_ids, g_map)
                    weights["graph"] = cfg.graph_weight

            fused = fuse_ranks(channels=channels, weights=weights, k=cfg.rrf_k, all_doc_ids=doc_ids)
            ranked_ids = [did for did, _, _ in fused]

            rec3_list.append(recall_at_k(ranked_ids, relevant, min(3, k)))
            reck_list.append(recall_at_k(ranked_ids, relevant, k))
            mrr_list.append(mrr_score(ranked_ids, relevant))
            ndcg_list.append(ndcg_at_k(ranked_ids, relevant, k))

        n = max(1, len(gold_cases))
        results[mode] = {
            "queries": len(gold_cases),
            "recall_at_3": round(sum(rec3_list) / n, 4),
            f"recall_at_{k}": round(sum(reck_list) / n, 4),
            "mrr": round(sum(mrr_list) / n, 4),
            f"ndcg_at_{k}": round(sum(ndcg_list) / n, 4),
        }

    graph_recommended = False
    delta: dict[str, float] = {}
    if "hybrid-rrf" in results and "hybrid-rrf+graph" in results:
        base_m = results["hybrid-rrf"]
        g_m = results["hybrid-rrf+graph"]
        delta = {
            f"delta_recall_at_{k}": round(g_m[f"recall_at_{k}"] - base_m[f"recall_at_{k}"], 4),
            "delta_mrr": round(g_m["mrr"] - base_m["mrr"], 4),
            f"delta_ndcg_at_{k}": round(g_m[f"ndcg_at_{k}"] - base_m[f"ndcg_at_{k}"], 4),
        }
        graph_recommended = (
            delta[f"delta_recall_at_{k}"] > 0.005
            or delta["delta_mrr"] > 0.005
            or delta[f"delta_ndcg_at_{k}"] > 0.005
        )

    return {
        "backend": hybrid.backend,
        "rrf_k": cfg.rrf_k,
        "k": k,
        "graph_enabled_default": cfg.graph_enabled_default,
        "graph_recommended": graph_recommended,
        "graph_delta": delta,
        "modes": results,
    }


def format_markdown(report: dict[str, Any]) -> str:
    k = report["k"]
    lines = [
        f"# Retrieval Ablation Raporu (backend={report['backend']}, rrf_k={report['rrf_k']}, k={k})",
        "",
        f"| Mod | Sorgu | Recall@3 | Recall@{k} | MRR | NDCG@{k} |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for mode, m in report["modes"].items():
        lines.append(
            f"| `{mode}` | {m['queries']} | {m['recall_at_3']:.4f} | {m[f'recall_at_{k}']:.4f} | {m['mrr']:.4f} | {m[f'ndcg_at_{k}']:.4f} |"
        )
    if report.get("graph_delta"):
        d = report["graph_delta"]
        rec_txt = "AÇIK önerilir" if report["graph_recommended"] else "VARSAYILAN KAPALI tutulmalı (ölçülebilir artış yok)"
        lines.extend([
            "",
            f"- **Graph Katkısı (`hybrid-rrf+graph` - `hybrid-rrf`):** "
            f"ΔRecall@{k}={d[f'delta_recall_at_{k}']:+.4f}, ΔMRR={d['delta_mrr']:+.4f}, ΔNDCG@{k}={d[f'delta_ndcg_at_{k}']:+.4f}",
            f"- **Karar:** {rec_txt}",
        ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="TRSQL Studio Retrieval Ablation (Recall@k, MRR, NDCG@k)")
    parser.add_argument("--k", type=int, default=5, help="Recall@k ve NDCG@k için k değeri (varsayılan: 5)")
    parser.add_argument("--use-e5", action="store_true", help="Yerel E5 modeli mevcutsa onu kullan")
    parser.add_argument("--output-json", type=str, default="", help="Sonucu JSON dosyasına kaydet")
    args = parser.parse_args()

    report = evaluate_modes(k=max(1, args.k), force_demo=not args.use_e5)
    print(format_markdown(report))
    if args.output_json:
        out_path = Path(args.output_json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
