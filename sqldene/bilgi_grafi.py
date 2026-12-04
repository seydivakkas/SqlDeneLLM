"""Hafif, tamamen yerel ve deterministik Bilgi Grafı (Graph RAG) katmanı.

Aktif veritabanı şeması, eşanlamlı kavramlar, Foreign Key ilişkileri, iş kuralları,
semantik KPI'lar ve AKTIF few-shot örneklerinden çok-tipli bir bilgi grafı kurar;
RAG-01/RAG-02 başlangıç düğümlerinden Personalized PageRank (PPR) yayılımı ile
bağlı tablo, kural, KPI ve örnek skorlarını güçlendirir.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class BilgiGrafi:
    """Çok-tipli ağırlıklı bilgi grafı (saf Python, sıfır dış servis)."""

    nodes: dict[str, dict[str, Any]] = field(default_factory=dict)
    adj: dict[str, list[tuple[str, float, str]]] = field(default_factory=dict)
    edges: list[tuple[str, str, float, str]] = field(default_factory=list)

    def add_node(self, node_id: str, kind: str, label: str, meta: dict[str, Any] | None = None) -> None:
        if node_id not in self.nodes:
            self.nodes[node_id] = {
                "id": node_id,
                "kind": kind,
                "label": label,
                "meta": dict(meta or {}),
            }
            self.adj.setdefault(node_id, [])

    def add_edge(self, src: str, dst: str, weight: float, rel: str, bidirectional: bool = True) -> None:
        if src not in self.nodes or dst not in self.nodes or src == dst:
            return
        w = float(weight)
        self.adj.setdefault(src, []).append((dst, w, rel))
        self.edges.append((src, dst, w, rel))
        if bidirectional:
            self.adj.setdefault(dst, []).append((src, w * 0.85, rel))

    def yayilim(
        self,
        seed_weights: dict[str, float],
        damping: float = 0.72,
        iterations: int = 12,
        top_k: int = 12,
    ) -> dict[str, Any]:
        """Personalized PageRank (PPR) ile başlangıç düğümlerinden graf yayılımı hesaplar."""
        t0 = time.perf_counter()
        if not self.nodes:
            return {
                "table_scores": {},
                "rule_scores": {},
                "kpi_scores": {},
                "fewshot_scores": {},
                "top_nodes": [],
                "subgraph_edges": [],
                "node_count": 0,
                "edge_count": 0,
                "duration_ms": 0.0,
            }

        valid_seeds = {k: float(v) for k, v in seed_weights.items() if k in self.nodes and float(v) > 0}
        if not valid_seeds:
            return {
                "table_scores": {},
                "rule_scores": {},
                "kpi_scores": {},
                "fewshot_scores": {},
                "top_nodes": [],
                "subgraph_edges": [],
                "node_count": len(self.nodes),
                "edge_count": len(self.edges),
                "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            }

        total_seed = sum(valid_seeds.values())
        personal = {k: v / total_seed for k, v in valid_seeds.items()}
        scores: dict[str, float] = {nid: personal.get(nid, 0.0) for nid in self.nodes}

        # Çıkış ağırlık toplamlarını önceden hesapla
        out_sum: dict[str, float] = {
            nid: sum(w for _, w, _ in nbrs) for nid, nbrs in self.adj.items()
        }

        for _ in range(max(1, int(iterations))):
            nxt: dict[str, float] = {
                nid: (1.0 - damping) * personal.get(nid, 0.0) for nid in self.nodes
            }
            dangling_mass = 0.0
            for nid, sc in scores.items():
                if sc <= 0.0:
                    continue
                tot_w = out_sum.get(nid, 0.0)
                if tot_w <= 0.0:
                    dangling_mass += sc
                    continue
                for nbr, w, _ in self.adj.get(nid, []):
                    nxt[nbr] += damping * sc * (w / tot_w)
            if dangling_mass > 0.0:
                for sid, p_val in personal.items():
                    nxt[sid] += damping * dangling_mass * p_val
            scores = nxt

        table_scores: dict[str, float] = {}
        rule_scores: dict[str, float] = {}
        kpi_scores: dict[str, float] = {}
        fewshot_scores: dict[str, float] = {}

        for nid, sc in scores.items():
            kind = self.nodes[nid]["kind"]
            lbl = self.nodes[nid]["label"]
            val = round(float(sc), 5)
            if kind == "table":
                table_scores[lbl] = val
            elif kind == "rule":
                rule_scores[lbl] = val
            elif kind == "kpi":
                kpi_scores[lbl] = val
            elif kind == "fewshot":
                fewshot_scores[lbl] = val

        ranked_nodes = sorted(
            (
                {
                    "node_id": nid,
                    "kind": self.nodes[nid]["kind"],
                    "label": self.nodes[nid]["label"],
                    "score": round(float(sc), 4),
                }
                for nid, sc in scores.items()
                if sc > 0.001
            ),
            key=lambda x: (-x["score"], x["node_id"]),
        )[:top_k]

        active_ids = {n["node_id"] for n in ranked_nodes}
        subgraph_edges = [
            {"source": s, "target": t, "rel": rel, "weight": round(w, 2)}
            for s, t, w, rel in self.edges
            if s in active_ids and t in active_ids
        ][:24]

        return {
            "table_scores": table_scores,
            "rule_scores": rule_scores,
            "kpi_scores": kpi_scores,
            "fewshot_scores": fewshot_scores,
            "top_nodes": ranked_nodes,
            "subgraph_edges": subgraph_edges,
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        }


def graf_olustur(
    catalog_data: dict[str, Any],
    synonyms: list[dict[str, str]] | None = None,
    few_shots: list[dict[str, Any]] | None = None,
) -> BilgiGrafi:
    """Aktif şema, FK'lar, iş kuralları, KPI'lar, eşanlamlılar ve few-shot'lardan BilgiGrafi kurar."""
    g = BilgiGrafi()
    tables = catalog_data.get("tables") or {}

    # 1. Tablolar ve sütunlar
    for tname, tinfo in tables.items():
        t_id = f"table:{tname}"
        g.add_node(t_id, "table", tname)
        for cname in (tinfo.get("columns") or {}).keys():
            c_id = f"column:{tname}.{cname}"
            g.add_node(c_id, "column", f"{tname}.{cname}")
            g.add_edge(t_id, c_id, 0.7, "HAS_COLUMN")

    # 2. Foreign Key ilişkileri (tekil & bileşik)
    for fk in catalog_data.get("foreign_keys") or []:
        ft = str(fk.get("from_table") or "")
        tt = str(fk.get("to_table") or "")
        if ft in tables and tt in tables:
            g.add_edge(f"table:{ft}", f"table:{tt}", 1.0, "FK_TO")
            raw_from = fk.get("from_columns")
            raw_to = fk.get("to_columns")
            f_cols = (
                [str(c).strip() for c in raw_from if str(c).strip()]
                if isinstance(raw_from, (list, tuple))
                else [c.strip() for c in str(fk.get("from_column") or "").split(",") if c.strip()]
            )
            t_cols = (
                [str(c).strip() for c in raw_to if str(c).strip()]
                if isinstance(raw_to, (list, tuple))
                else [c.strip() for c in str(fk.get("to_column") or "").split(",") if c.strip()]
            )
            for fc, tc in zip(f_cols, t_cols):
                g.add_edge(f"column:{ft}.{fc}", f"column:{tt}.{tc}", 0.9, "FK_COL")

    # 3. İş kuralları
    for idx, rule in enumerate(catalog_data.get("business_rules") or []):
        rid = str(rule.get("id") or f"R_{idx}")
        r_node = f"rule:{rid}"
        g.add_node(r_node, "rule", rid, {"title": rule.get("title", "")})
        for tbl in rule.get("tables") or []:
            if tbl in tables:
                g.add_edge(f"table:{tbl}", r_node, 1.0, "GOVERNED_BY")

    # 4. Onaylı Semantik KPI'lar
    for idx, kpi in enumerate(catalog_data.get("kpis") or []):
        if not kpi.get("approved"):
            continue
        kid = str(kpi.get("id") or kpi.get("name") or f"KPI_{idx}")
        k_node = f"kpi:{kid}"
        g.add_node(k_node, "kpi", kid, {"name": kpi.get("name", "")})
        for tbl in kpi.get("tables") or []:
            if tbl in tables:
                g.add_edge(f"table:{tbl}", k_node, 1.0, "DEFINES_KPI")

    # 5. AKTIF Few-Shot örnekleri
    for idx, fs in enumerate(few_shots or []):
        fs_id = str(fs.get("id") or f"FS_{idx}")
        f_node = f"fewshot:{fs_id}"
        g.add_node(f_node, "fewshot", fs_id)
        for tbl in fs.get("tables") or []:
            if tbl in tables:
                g.add_edge(f_node, f"table:{tbl}", 0.85, "USES_TABLE")

    # 6. Eşanlamlı kavramlar (RAG-01)
    for item in (synonyms or [])[:150]:
        phrase = str(item.get("phrase") or "").strip().lower()
        target = str(item.get("target") or "").strip()
        if not phrase or not target:
            continue
        s_node = f"synonym:{phrase}"
        g.add_node(s_node, "synonym", phrase)
        if target in tables:
            g.add_edge(s_node, f"table:{target}", 0.85, "MAPS_TO")
        elif "." in target:
            t_part = target.split(".", 1)[0]
            if f"column:{target}" in g.nodes:
                g.add_edge(s_node, f"column:{target}", 0.85, "MAPS_TO")
            elif t_part in tables:
                g.add_edge(s_node, f"table:{t_part}", 0.7, "MAPS_TO")

    return g
