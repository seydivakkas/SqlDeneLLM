"""Tablo bağlantı motoru: Foreign Key grafı üzerinde BFS ile en kısa JOIN yolları."""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any


def _normalize_fks(fks: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    adj: dict[str, list[dict[str, str]]] = defaultdict(list)
    for fk in fks:
        ft = fk["from_table"]
        fc = fk["from_column"]
        tt = fk["to_table"]
        tc = fk["to_column"]
        adj[ft].append({
            "from_table": ft,
            "from_column": fc,
            "to_table": tt,
            "to_column": tc,
            "join": f"{ft}.{fc} = {tt}.{tc}",
        })
        adj[tt].append({
            "from_table": tt,
            "from_column": tc,
            "to_table": ft,
            "to_column": fc,
            "join": f"{tt}.{tc} = {ft}.{fc}",
        })
    return adj


def shortest_paths(
    fks: list[dict[str, str]],
    source: str,
    target: str,
) -> list[list[dict[str, str]]]:
    """İki tablo arasındaki tüm en kısa FK bağlantı yollarını BFS ile bulur."""
    if source == target:
        return [[]]
    adj = _normalize_fks(fks)
    if source not in adj or target not in adj:
        return []

    queue: deque[tuple[str, list[dict[str, str]]]] = deque([(source, [])])
    best_depth: dict[str, int] = {source: 0}
    results: list[list[dict[str, str]]] = []
    min_len: int | None = None

    while queue:
        curr, path = queue.popleft()
        if min_len is not None and len(path) >= min_len:
            continue
        for edge in adj[curr]:
            nxt = edge["to_table"]
            if any(step["from_table"] == nxt or step["to_table"] == nxt for step in path):
                continue
            new_path = path + [edge]
            if nxt == target:
                if min_len is None or len(new_path) < min_len:
                    min_len = len(new_path)
                    results = [new_path]
                elif len(new_path) == min_len:
                    results.append(new_path)
            else:
                prev_best = best_depth.get(nxt)
                if prev_best is None or len(new_path) <= prev_best:
                    best_depth[nxt] = len(new_path)
                    queue.append((nxt, new_path))
    return results


def connection_plan(
    tables: list[str],
    fks: list[dict[str, str]],
) -> dict[str, Any]:
    """Seçilen bütün tabloları ortak bağlantı planında birleştirir ve belirsizlikleri raporlar."""
    unique_tables = list(dict.fromkeys(t for t in tables if t))
    if len(unique_tables) <= 1:
        return {
            "tables": unique_tables,
            "edges": [],
            "ambiguities": [],
            "connected": True,
        }

    anchor = unique_tables[0]
    connected_tables: set[str] = {anchor}
    selected_edges: list[dict[str, str]] = []
    seen_joins: set[tuple[str, str]] = set()
    ambiguities: list[dict[str, Any]] = []
    all_connected = True

    for target in unique_tables[1:]:
        if target in connected_tables:
            continue
        candidate_paths: list[list[dict[str, str]]] = []
        best_len: int | None = None
        for src in sorted(connected_tables):
            paths = shortest_paths(fks, src, target)
            for p in paths:
                if best_len is None or len(p) < best_len:
                    best_len = len(p)
                    candidate_paths = [p]
                elif len(p) == best_len:
                    candidate_paths.append(p)

        if not candidate_paths:
            all_connected = False
            continue

        if len(candidate_paths) > 1:
            ambiguities.append({
                "target": target,
                "candidate_count": len(candidate_paths),
                "paths": [[e["join"] for e in p] for p in candidate_paths],
            })

        chosen = candidate_paths[0]
        for edge in chosen:
            connected_tables.add(edge["from_table"])
            connected_tables.add(edge["to_table"])
            pair = tuple(sorted([edge["from_table"], edge["to_table"]]))
            if pair not in seen_joins:
                seen_joins.add(pair)
                selected_edges.append(edge)

    return {
        "tables": sorted(connected_tables),
        "edges": selected_edges,
        "ambiguities": ambiguities,
        "connected": all_connected,
    }


def _singular_table_variants(table_name: str) -> list[str]:
    low = table_name.lower().strip()
    variants = [low]
    if low.endswith("ies") and len(low) > 3:
        variants.append(low[:-3] + "y")
    if low.endswith("s") and len(low) > 2:
        variants.append(low[:-1])
    for suffix in ("lar", "ler"):
        if low.endswith(suffix) and len(low) > len(suffix) + 1:
            variants.append(low[: -len(suffix)])
    return list(dict.fromkeys(variants))


def infer_virtual_fks(
    tables_meta: dict[str, Any],
    existing_fks: list[dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    """Resmi FK kısıtı olmayan tablolarda *_id / id / *_no sütunlarından sanal FK ilişkileri çıkarır."""
    result: list[dict[str, str]] = []
    covered: set[tuple[str, str]] = set()
    for fk in existing_fks or []:
        ft = fk.get("from_table", "")
        fc = fk.get("from_column", "")
        tt = fk.get("to_table", "")
        tc = fk.get("to_column", "")
        if ft and fc and tt and tc:
            result.append({
                "from_table": ft,
                "from_column": fc,
                "to_table": tt,
                "to_column": tc,
                "inferred": bool(fk.get("inferred", False)),
            })
            covered.add((ft, fc))

    pk_suffixes = ("_id", "_no", "_kod", "_kodu", "_key")
    pk_by_table: dict[str, str] = {}
    parent_lookup: dict[str, tuple[str, str]] = {}

    for tname, tinfo in tables_meta.items():
        cols = list((tinfo.get("columns") or {}).keys())
        pks = list(tinfo.get("primary_keys") or [])
        pk_col = pks[0] if pks else None
        if not pk_col:
            for c in cols:
                if c == "id" or c.endswith(pk_suffixes):
                    pk_col = c
                    break
        if not pk_col:
            continue
        pk_by_table[tname] = pk_col
        if pk_col != "id":
            parent_lookup.setdefault(pk_col, (tname, pk_col))
        for var in _singular_table_variants(tname):
            parent_lookup.setdefault(f"{var}_id", (tname, pk_col))
            if pk_col.endswith(("_no", "_kod", "_kodu")):
                suf = "_" + pk_col.split("_")[-1]
                parent_lookup.setdefault(f"{var}{suf}", (tname, pk_col))

    for tname, tinfo in tables_meta.items():
        own_pk = pk_by_table.get(tname)
        for cname in (tinfo.get("columns") or {}).keys():
            if cname == own_pk or (tname, cname) in covered:
                continue
            target = parent_lookup.get(cname)
            if not target:
                continue
            ptable, ppk = target
            if ptable == tname:
                continue
            covered.add((tname, cname))
            result.append({
                "from_table": tname,
                "from_column": cname,
                "to_table": ptable,
                "to_column": ppk,
                "inferred": True,
            })

    return result
