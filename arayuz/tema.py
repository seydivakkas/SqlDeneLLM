"""TRSQL Studio görsel tema, rozetler, SVG tablo grafı ve SVG veri grafikleri."""

from __future__ import annotations

import html
from typing import Any

import streamlit as st

CUSTOM_CSS = """
<style>
:root {
  --nav: #12243d;
  --blue: #205bb0;
  --bg: #f3f6fa;
  --line: #dce4ed;
  --ink: #192b42;
  --muted: #60738a;
}
.stApp { background-color: var(--bg); color: var(--ink); }
section[data-testid="stSidebar"] {
  background-color: var(--nav);
  color: #c5d5e8;
}
section[data-testid="stSidebar"] * { color: #e2ecf8; }
section[data-testid="stSidebar"] .stRadio label {
  padding: 4px 6px;
  border-radius: 6px;
}
.trsql-topbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 18px;
  background: #ffffff;
  border: 1px solid #dce4ed;
  border-radius: 12px;
  margin-bottom: 16px;
}
.trsql-chip {
  display: inline-block;
  padding: 3px 10px;
  border-radius: 20px;
  font-size: 11px;
  border: 1px solid #dce4ed;
  background: #f8fafc;
  color: #49647f;
  margin-left: 6px;
}
.trsql-chip.ok { background: #e8f5ed; color: #21764c; border-color: #c3e6d2; }
.trsql-chip.warn { background: #fff3e0; color: #855713; border-color: #f1d7ad; }
.trsql-card {
  background: #ffffff;
  border: 1px solid #dce4ed;
  border-radius: 12px;
  padding: 16px 18px;
  margin-bottom: 12px;
}
.trsql-eyebrow {
  color: #3569a7;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 1.5px;
  text-transform: uppercase;
}
.trsql-kpi {
  font-size: 32px;
  font-weight: 800;
  color: #174d95;
}
</style>
"""


def inject_css() -> None:
    """TRSQL Studio özel CSS temasını Streamlit sayfasına uygular."""
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def chip(text: str, kind: str = "") -> str:
    """Durum rozeti HTML parçası üretir."""
    cls = f"trsql-chip {kind}".strip()
    return f'<span class="{cls}">{html.escape(str(text))}</span>'


def topbar(page_title: str, services: dict[str, Any], active_model: str = "qwen3.5:4b") -> None:
    """Üst durum çubuğunu (LLM, PostgreSQL, Canlı/Demo ve 4 RAG motoru rozetleri) çizer."""
    mode_kind = "ok" if services.get("mode_label") == "CANLI" else "warn"
    pg_chip = chip("PostgreSQL: Açık", "ok") if services.get("postgres") else chip("PostgreSQL: Kapalı", "warn")
    ol_chip = chip(f"{active_model}: Açık", "ok") if services.get("ollama") else chip(f"{active_model}: Kapalı", "warn")
    mode_chip = chip(services.get("mode_label", "DEMO · Bağlı değil"), mode_kind)

    rag1 = chip("RAG-01: Schema Linking (Ek Kırpma + Kavram)", "ok")
    rag2 = (
        chip("RAG-02: e5_local + BM25 + RRF", "ok")
        if services.get("e5_local")
        else chip("RAG-02: Trigram + BM25 + RRF", "warn")
    )
    rag3 = chip("RAG-03: Foreign Key Graph (BFS)", "ok")
    rag4 = chip("RAG-04: Few-Shot Retrieval", "ok")

    st.markdown(
        f'<div class="trsql-topbar" style="flex-direction:column;align-items:stretch;gap:8px;">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">'
        f'<div><strong>Çalışma Alanı</strong> / {html.escape(page_title)}</div>'
        f'<div>{ol_chip}{pg_chip}{mode_chip}</div>'
        f'</div>'
        f'<div style="display:flex;flex-wrap:wrap;gap:4px;border-top:1px solid #edf1f6;padding-top:7px;">'
        f'<span style="font-size:11px;color:#60738a;margin-right:4px;align-self:center;"><strong>Aktif RAG Hattı:</strong></span>'
        f'{rag1}{rag2}{rag3}{rag4}'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def _short_pg_type(raw_type: str) -> str:
    """PostgreSQL veri tipini ER diyagramı kutuları için kısa etikete dönüştürür."""
    t = str(raw_type or "TEXT").strip().upper()
    if t.startswith("BIGINT") or t == "INT8":
        return "BIGINT"
    if t.startswith(("INT", "SMALLINT", "SERIAL")):
        return "INT"
    if t.startswith(("NUMERIC", "DECIMAL", "DOUBLE", "REAL", "FLOAT")):
        return "NUM"
    if t.startswith(("TIMESTAMP", "TIMESTAMPTZ")):
        return "TS"
    if t == "DATE":
        return "DATE"
    if t.startswith("BOOL"):
        return "BOOL"
    if "JSON" in t:
        return "JSON"
    return "TXT"


def _fk_edge_label_pill(
    lx: float,
    ly: float,
    label_txt: str,
    tip: str,
    *,
    is_composite: bool = False,
    is_active: bool = False,
) -> str:
    """FK oku üzerindeki okunabilir etiket kutusunu (pill) üretir."""
    safe_txt = html.escape(label_txt)
    bw = max(72, min(176, len(label_txt) * 6 + 18))
    bh = 18
    bx = lx - bw / 2
    by = ly - bh / 2
    if is_composite:
        bg, bd, fg = "#ede9fe", "#7c3aed", "#5b21b6"
    elif is_active:
        bg, bd, fg = "#dbeafe", "#1d4ed8", "#1e3a8a"
    else:
        bg, bd, fg = "#ffffff", "#94a3b8", "#334155"
    return (
        f'<g><rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh}" rx="9" '
        f'fill="{bg}" stroke="{bd}" stroke-width="1.1"/>'
        f'<text x="{lx:.1f}" y="{ly + 3.5:.1f}" text-anchor="middle" '
        f'font-family="sans-serif" font-size="9.5" font-weight="700" fill="{fg}">{safe_txt}</text>'
        f"<title>{tip}</title></g>"
    )


def _order_tables_topologically(
    table_names: list[str],
    fks_list: list[dict[str, Any]],
    fk_count_by_table: dict[str, int],
) -> list[str]:
    """FK zincirini koruyarak komşu ilişkileri yan yana dizer (sıfır gereksiz çapraz ok hedefi)."""
    valid_set = set(table_names)
    adj: dict[str, list[str]] = {t: [] for t in table_names}
    for fk in fks_list:
        ft = str(fk.get("from_table") or "")
        tt = str(fk.get("to_table") or "")
        if ft in valid_set and tt in valid_set and ft != tt:
            if tt not in adj[ft]:
                adj[ft].append(tt)
            if ft not in adj[tt]:
                adj[tt].append(ft)

    for neighbors in adj.values():
        neighbors.sort(key=lambda t: (fk_count_by_table.get(t, 0), t))

    roots = sorted(table_names, key=lambda t: (fk_count_by_table.get(t, 0), len(adj[t]), t))
    ordered: list[str] = []
    visited: set[str] = set()
    # DFS zincir sırası: customers -> orders -> order_items -> products gibi doğrusal zincirler bitişik kalır.
    for root in roots:
        if root in visited:
            continue
        stack = [root]
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            ordered.append(cur)
            # Öncelik: daha az derece/daha düşük FK sayılı düğüm önce gelsin
            nxt_list = [n for n in adj[cur] if n not in visited]
            for n in reversed(nxt_list):
                stack.append(n)
    return ordered


def fk_graph_svg(
    highlight_tables: list[str] | None = None,
    catalog_data: dict[str, Any] | None = None,
) -> str:
    """Seçili veritabanı/şema için ok etiketli, veri tipli ve çakışmasız dinamik ER diyagramı çizer."""
    hi = set(highlight_tables or [])
    schema_name = str((catalog_data or {}).get("schema") or "lab")
    tables_dict = (catalog_data or {}).get("tables") or {}
    fks_list = (catalog_data or {}).get("foreign_keys") or []

    arrow_paths: list[str] = []
    arrow_labels: list[str] = []

    if not tables_dict:
        box_w = 185
        # (name, x, y, [(label, role, dtype), ...], total_cols)
        boxes: list[tuple[str, int, int, list[tuple[str, str, str]], int]] = [
            ("customers", 20, 48, [("PK customer_id", "PK", "INT"), ("customer_name", "", "TXT"), ("city", "", "TXT")], 3),
            ("orders", 275, 48, [("PK order_id", "PK", "INT"), ("FK customer_id", "FK", "INT"), ("order_date", "", "DATE"), ("status", "", "TXT")], 4),
            ("order_items", 530, 48, [("PK item_id", "PK", "INT"), ("FK order_id", "FK", "INT"), ("FK product_id", "FK", "INT"), ("quantity", "", "INT"), ("net_amount", "", "NUM")], 5),
            ("products", 785, 48, [("PK product_id", "PK", "INT"), ("product_name", "", "TXT"), ("unit_cost", "", "NUM")], 3),
        ]
        demo_edges = [
            (275, 108, 205, 108, "customer_id (N:1)", "orders.customer_id → customers.customer_id"),
            (530, 108, 460, 108, "order_id (N:1)", "order_items.order_id → orders.order_id"),
            (715, 128, 785, 128, "product_id (N:1)", "order_items.product_id → products.product_id"),
        ]
        for sx, sy, ex, ey, lbl, tip in demo_edges:
            mx, my = (sx + ex) / 2, (sy + ey) / 2
            arrow_paths.append(
                f'<path d="M{sx} {sy} H{ex}" fill="none" stroke="#557ba7" stroke-width="2" marker-end="url(#arr)"><title>{html.escape(tip)}</title></path>'
            )
            arrow_labels.append(_fk_edge_label_pill(mx, my, lbl, html.escape(tip)))
        view_w, view_h = 990, 225
        tbl_count, fk_count = 4, 3
    else:
        fk_cols_by_table: dict[str, set[str]] = {}
        fk_count_by_table: dict[str, int] = {}
        for fk in fks_list:
            ft = fk.get("from_table", "")
            raw_from = fk.get("from_columns")
            f_cols = (
                [str(c).strip() for c in raw_from if str(c).strip()]
                if isinstance(raw_from, (list, tuple))
                else [c.strip() for c in str(fk.get("from_column") or "").split(",") if c.strip()]
            )
            for fc_item in f_cols:
                fk_cols_by_table.setdefault(ft, set()).add(fc_item)
            fk_count_by_table[ft] = fk_count_by_table.get(ft, 0) + 1

        ordered_names = _order_tables_topologically(list(tables_dict.keys()), fks_list, fk_count_by_table)
        per_row = min(4, max(2, len(ordered_names))) if len(ordered_names) > 1 else 1
        box_w = 215
        gap_x = 130
        gap_y = 78
        margin_x = 24
        margin_y = 48

        # (tname, [(label, role, dtype)], box_h, total_cols)
        prepared: list[tuple[str, list[tuple[str, str, str]], int, int]] = []
        for tname in ordered_names:
            tmeta = tables_dict[tname]
            pks = set(tmeta.get("primary_keys") or [])
            fks_here = fk_cols_by_table.get(tname, set())
            cols_meta = tmeta.get("columns") or {}
            col_items: list[tuple[str, str, str]] = []
            for idx, (cname, cinfo) in enumerate(cols_meta.items()):
                dtype = _short_pg_type((cinfo or {}).get("type", "TEXT"))
                is_pk = cname in pks or (not pks and idx == 0 and cname.endswith("_id"))
                if is_pk:
                    col_items.append((f"PK {cname}", "PK", dtype))
                elif cname in fks_here:
                    col_items.append((f"FK {cname}", "FK", dtype))
                else:
                    col_items.append((cname, "", dtype))
            total_cols = len(col_items)
            if len(col_items) > 7:
                hidden = len(col_items) - 6
                col_items = col_items[:6] + [(f"... (+{hidden} sütun)", "MORE", "")]
            box_h = 42 + max(1, len(col_items)) * 19
            prepared.append((tname, col_items, box_h, total_cols))

        row_heights: dict[int, int] = {}
        for idx, (_, _, box_h, _) in enumerate(prepared):
            r = idx // per_row
            row_heights[r] = max(row_heights.get(r, 0), box_h)

        row_y: dict[int, int] = {}
        cur_y = margin_y
        max_row = (len(prepared) - 1) // per_row
        for r in range(max_row + 1):
            row_y[r] = cur_y
            cur_y += row_heights[r] + gap_y

        boxes = []
        pos: dict[str, tuple[int, int, int, int, int, int]] = {}
        for idx, (tname, col_items, box_h, total_cols) in enumerate(prepared):
            r = idx // per_row
            c = idx % per_row
            x = margin_x + c * (box_w + gap_x)
            y = row_y[r]
            boxes.append((tname, x, y, col_items, total_cols))
            pos[tname] = (x, y, box_w, box_h, r, c)

        lane_used: dict[int, int] = {}
        extra_bottom = 0
        for idx, fk in enumerate(fks_list):
            ft, fc = fk.get("from_table", ""), fk.get("from_column", "")
            tt, tc = fk.get("to_table", ""), fk.get("to_column", "")
            raw_from = fk.get("from_columns")
            f_cols = (
                [str(c).strip() for c in raw_from if str(c).strip()]
                if isinstance(raw_from, (list, tuple))
                else [c.strip() for c in str(fc).split(",") if c.strip()]
            )
            is_composite = len(f_cols) > 1
            if ft not in pos or tt not in pos:
                continue
            x1, y1, w1, h1, r1, c1 = pos[ft]
            x2, y2, w2, h2, r2, c2 = pos[tt]
            is_active = bool(hi and ft in hi and tt in hi)

            if is_composite:
                short_cols = ", ".join(f_cols[:2]) + ("…" if len(f_cols) > 2 else "")
                lbl_txt = f"BİLEŞİK ({len(f_cols)}) · {short_cols}"
            elif fc == tc:
                lbl_txt = f"{fc} (N:1)"
            else:
                lbl_txt = f"{fc} → {tc} (N:1)"
            if len(lbl_txt) > 26:
                lbl_txt = lbl_txt[:24] + "…"
            tip = html.escape(f"{ft}.{fc} → {tt}.{tc}")

            if ft == tt:
                sx, sy = x1 + w1, y1 + 42
                ex, ey = x1 + w1, y1 + min(h1 - 14, 78)
                d = f"M{sx} {sy} C{sx + 46} {sy - 10}, {ex + 46} {ey + 10}, {ex} {ey}"
                lx, ly = sx + 48, (sy + ey) / 2
            elif r1 == r2 and abs(c1 - c2) <= 1:
                offset = ((idx % 3) - 1) * 12
                cy1 = y1 + min(h1 - 16, 48 + (idx % 4) * 10)
                cy2 = y2 + min(h2 - 16, 48 + (idx % 4) * 10)
                if x1 > x2:
                    sx, ex = x1, x2 + w2
                else:
                    sx, ex = x1 + w1, x2
                mx = (sx + ex) / 2
                d = f"M{sx} {cy1} C{mx} {cy1 + offset}, {mx} {cy2 - offset}, {ex} {cy2}"
                lx, ly = mx, (cy1 + cy2) / 2
            elif r1 == r2 and abs(c1 - c2) > 1:
                # Aynı satırda ara tablo(lar) varsa alt yönlendirme kanalından geç
                lane_idx = lane_used.get(r1, 0)
                lane_used[r1] = lane_idx + 1
                lane_y = row_y[r1] + row_heights[r1] + 24 + lane_idx * 24
                if r1 == max_row:
                    extra_bottom = max(extra_bottom, 24 + (lane_idx + 1) * 24)
                sx = x1 + w1 * 0.5 + (lane_idx % 2) * 14
                ex = x2 + w2 * 0.5 - (lane_idx % 2) * 14
                sy = y1 + h1
                ey = y2 + h2
                d = f"M{sx:.1f} {sy} C{sx:.1f} {lane_y}, {ex:.1f} {lane_y}, {ex:.1f} {ey}"
                lx, ly = (sx + ex) / 2, lane_y - 10
            else:
                offset = ((idx % 3) - 1) * 14
                sx = x1 + w1 / 2 + offset
                ex = x2 + w2 / 2 + offset
                sy = y1 if y1 > y2 else y1 + h1
                ey = y2 + h2 if y1 > y2 else y2
                my = (sy + ey) / 2
                d = f"M{sx:.1f} {sy} C{sx:.1f} {my}, {ex:.1f} {my}, {ex:.1f} {ey}"
                lx, ly = (sx + ex) / 2, my

            if is_composite:
                stroke_col, stroke_w, marker_ref = "#7c3aed", "2.2", "url(#arr-comp)"
            elif is_active:
                stroke_col, stroke_w, marker_ref = "#1d4ed8", "2.4", "url(#arr-active)"
            else:
                stroke_col, stroke_w, marker_ref = "#64748b", "1.8", "url(#arr)"

            arrow_paths.append(
                f'<path d="{d}" fill="none" stroke="{stroke_col}" stroke-width="{stroke_w}" marker-end="{marker_ref}"><title>{tip}</title></path>'
            )
            arrow_labels.append(
                _fk_edge_label_pill(lx, ly, lbl_txt, tip, is_composite=is_composite, is_active=is_active)
            )

        cols_used = min(per_row, len(prepared))
        view_w = max(660, margin_x * 2 + cols_used * box_w + max(0, cols_used - 1) * gap_x)
        view_h = max(210, cur_y - gap_y + 32 + extra_bottom)
        tbl_count = len(prepared)
        fk_count = len(fks_list)

    svg_boxes: list[str] = []
    for name, x, y, col_items, total_cols in boxes:
        w = box_w
        h = 42 + max(1, len(col_items)) * 19
        is_hi = name in hi
        is_dimmed = bool(hi) and not is_hi
        stroke = "#1d4ed8" if is_hi else ("#cbd5e1" if is_dimmed else "#94a3b8")
        stroke_w = "2.2" if is_hi else ("1.0" if is_dimmed else "1.4")
        header_bg = "#dbeafe" if is_hi else ("#f1f5f9" if is_dimmed else "#eef4fb")
        accent_bar = "#1d4ed8" if is_hi else ("#cbd5e1" if is_dimmed else "#64748b")
        group_opacity = ' opacity="0.48"' if is_dimmed else ""

        rows_svg: list[str] = []
        for i, (label_txt, role, dtype) in enumerate(col_items):
            ry = y + 48 + i * 19
            if role == "PK":
                badge = f'<rect x="{x + 8}" y="{ry - 10}" width="22" height="13" rx="3" fill="#fef3c7" stroke="#d97706" stroke-width="0.8"/>'
                col_fill, fw = "#92400e", "700"
                txt_x = x + 11
            elif role == "FK":
                badge = f'<rect x="{x + 8}" y="{ry - 10}" width="22" height="13" rx="3" fill="#dbeafe" stroke="#2563eb" stroke-width="0.8"/>'
                col_fill, fw = "#1e40af", "600"
                txt_x = x + 11
            else:
                badge = ""
                col_fill, fw = ("#64748b", "400") if role == "MORE" else ("#334155", "400")
                txt_x = x + 10
            type_svg = (
                f'<text x="{x + w - 9}" y="{ry}" text-anchor="end" font-family="monospace" font-size="9" fill="#64748b">{html.escape(dtype)}</text>'
                if dtype
                else ""
            )
            rows_svg.append(
                f"{badge}"
                f'<text x="{txt_x}" y="{ry}" font-family="monospace" font-size="10.5" font-weight="{fw}" fill="{col_fill}">{html.escape(label_txt[:22])}</text>'
                f"{type_svg}"
            )

        svg_boxes.append(
            f'<g filter="url(#box-shadow)"{group_opacity}>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#ffffff" stroke="{stroke}" stroke-width="{stroke_w}"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="30" rx="8" fill="{header_bg}"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="4" rx="2" fill="{accent_bar}"/>'
            f'<text x="{x + 10}" y="{y + 21}" font-family="sans-serif" font-weight="700" font-size="12" fill="#0f172a">{html.escape(name[:22])}</text>'
            f'<text x="{x + w - 9}" y="{y + 20}" text-anchor="end" font-family="sans-serif" font-size="9.5" fill="#475569">{total_cols} sütun</text>'
            f'{"".join(rows_svg)}</g>'
        )

    header_pill = (
        f'<text x="24" y="24" font-family="sans-serif" font-size="11.5" font-weight="700" fill="#1e293b">'
        f'Şema: {html.escape(schema_name)} · {tbl_count} tablo · {fk_count} ilişki</text>'
        f'<text x="{view_w - 24}" y="24" text-anchor="end" font-family="sans-serif" font-size="10" fill="#475569">'
        f'PK: Birincil Anahtar · FK: Yabancı Anahtar · N:1 İlişki · Mor: Bileşik FK</text>'
    )

    return (
        f'<svg viewBox="0 0 {view_w} {view_h}" style="width:100%;height:auto;background:#f8fafc;border:1px solid #cbd5e1;border-radius:12px">'
        '<defs>'
        '<filter id="box-shadow" x="-5%" y="-5%" width="110%" height="115%">'
        '<feDropShadow dx="0" dy="2" stdDeviation="2.5" flood-color="#0f172a" flood-opacity="0.08"/>'
        "</filter>"
        '<marker id="arr" markerWidth="8" markerHeight="8" refX="7" refY="3.5" orient="auto">'
        '<path d="M0 0L7 3.5L0 7z" fill="#64748b"/></marker>'
        '<marker id="arr-active" markerWidth="8" markerHeight="8" refX="7" refY="3.5" orient="auto">'
        '<path d="M0 0L7 3.5L0 7z" fill="#1d4ed8"/></marker>'
        '<marker id="arr-comp" markerWidth="8" markerHeight="8" refX="7" refY="3.5" orient="auto">'
        '<path d="M0 0L7 3.5L0 7z" fill="#7c3aed"/></marker>'
        "</defs>"
        + header_pill
        + "".join(arrow_paths)
        + "".join(svg_boxes)
        + "".join(arrow_labels)
        + "</svg>"
    )
