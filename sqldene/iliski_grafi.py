"""Tablo bağlantı motoru: Foreign Key grafı üzerinde BFS ile en kısa JOIN yolları."""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any


def _fk_col_pairs(fk: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Tekil veya bileşik FK/kenar sözlüğünden kaynak ve hedef sütun listelerini çıkarır."""
    raw_from = fk.get("from_columns")
    if isinstance(raw_from, (list, tuple)):
        from_cols = [str(c).strip() for c in raw_from if str(c).strip()]
    else:
        from_cols = [c.strip() for c in str(fk.get("from_column") or "").split(",") if c.strip()]

    raw_to = fk.get("to_columns")
    if isinstance(raw_to, (list, tuple)):
        to_cols = [str(c).strip() for c in raw_to if str(c).strip()]
    else:
        to_cols = [c.strip() for c in str(fk.get("to_column") or "").split(",") if c.strip()]
    return from_cols, to_cols


def format_join_condition(
    from_table: str,
    from_cols: list[str],
    to_table: str,
    to_cols: list[str],
) -> str:
    """Tekil veya bileşik FK için `a.c1 = b.p1 AND a.c2 = b.p2` biçiminde JOIN koşulu üretir."""
    pairs = list(zip(from_cols, to_cols))
    if not pairs:
        return f"{from_table}.{', '.join(from_cols)} = {to_table}.{', '.join(to_cols)}"
    return " AND ".join(f"{from_table}.{fc} = {to_table}.{tc}" for fc, tc in pairs)


def _normalize_fks(fks: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    adj: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for fk in fks:
        ft = fk["from_table"]
        tt = fk["to_table"]
        from_cols, to_cols = _fk_col_pairs(fk)
        fc = ", ".join(from_cols)
        tc = ", ".join(to_cols)
        fwd: dict[str, Any] = {
            "from_table": ft,
            "from_column": fc,
            "from_columns": from_cols,
            "to_table": tt,
            "to_column": tc,
            "to_columns": to_cols,
            "join": format_join_condition(ft, from_cols, tt, to_cols),
        }
        rev: dict[str, Any] = {
            "from_table": tt,
            "from_column": tc,
            "from_columns": to_cols,
            "to_table": ft,
            "to_column": fc,
            "to_columns": from_cols,
            "join": format_join_condition(tt, to_cols, ft, from_cols),
        }
        if fk.get("from_schema"):
            fwd["from_schema"] = fk["from_schema"]
            rev["to_schema"] = fk["from_schema"]
        if fk.get("to_schema"):
            fwd["to_schema"] = fk["to_schema"]
            rev["from_schema"] = fk["to_schema"]
        adj[ft].append(fwd)
        adj[tt].append(rev)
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
        tt = fk.get("to_table", "")
        from_cols, to_cols = _fk_col_pairs(fk)
        fc = ", ".join(from_cols) if from_cols else fk.get("from_column", "")
        tc = ", ".join(to_cols) if to_cols else fk.get("to_column", "")
        if ft and fc and tt and tc:
            entry: dict[str, Any] = {
                "from_table": ft,
                "from_column": fc,
                "to_table": tt,
                "to_column": tc,
                "inferred": bool(fk.get("inferred", False)),
            }
            if len(from_cols) > 1 and len(from_cols) == len(to_cols):
                entry["from_columns"] = from_cols
                entry["to_columns"] = to_cols
            result.append(entry)
            for col_item in (from_cols or [fc]):
                covered.add((ft, col_item))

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
