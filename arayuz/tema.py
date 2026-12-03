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


def fk_graph_svg(
    highlight_tables: list[str] | None = None,
    catalog_data: dict[str, Any] | None = None,
) -> str:
    """Seçili veritabanı/şema için tablo kutularını ve FK oklarını dinamik SVG graf olarak çizer."""
    hi = set(highlight_tables or [])
    tables_dict = (catalog_data or {}).get("tables") or {}
    fks_list = (catalog_data or {}).get("foreign_keys") or []

    if not tables_dict:
        boxes = [
            ("customers", 15, 30, ["PK customer_id", "customer_name", "city"]),
            ("orders", 215, 30, ["PK order_id", "FK customer_id", "order_date", "status"]),
            ("order_items", 430, 30, ["PK item_id", "FK order_id", "FK product_id", "quantity", "net_amount"]),
            ("products", 650, 30, ["PK product_id", "product_name", "unit_cost"]),
        ]
        arrows = [
            '<path d="M215 80 H175" fill="none" stroke="#557ba7" stroke-width="2" marker-end="url(#arr)"/>',
            '<path d="M430 80 H385" fill="none" stroke="#557ba7" stroke-width="2" marker-end="url(#arr)"/>',
            '<path d="M595 100 H650" fill="none" stroke="#557ba7" stroke-width="2" marker-end="url(#arr)"/>',
        ]
        box_w = 165
        view_w, view_h = 830, 190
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

        ordered_names = sorted(tables_dict.keys(), key=lambda t: (fk_count_by_table.get(t, 0), t))
        per_row = min(4, max(2, len(ordered_names))) if len(ordered_names) > 1 else 1
        box_w = 195
        gap_x = 55
        gap_y = 48
        margin_x = 20
        margin_y = 25

        prepared: list[tuple[str, list[str], int]] = []
        for tname in ordered_names:
            tmeta = tables_dict[tname]
            pks = set(tmeta.get("primary_keys") or [])
            fks_here = fk_cols_by_table.get(tname, set())
            cols_meta = tmeta.get("columns") or {}
            col_labels: list[str] = []
            for idx, cname in enumerate(cols_meta.keys()):
                is_pk = cname in pks or (not pks and idx == 0 and cname.endswith("_id"))
                if is_pk:
                    col_labels.append(f"PK {cname}")
                elif cname in fks_here:
                    col_labels.append(f"FK {cname}")
                else:
                    col_labels.append(cname)
            if len(col_labels) > 7:
                hidden = len(col_labels) - 6
                col_labels = col_labels[:6] + [f"... (+{hidden} sütun)"]
            box_h = 38 + max(1, len(col_labels)) * 19
            prepared.append((tname, col_labels, box_h))

        row_heights: dict[int, int] = {}
        for idx, (_, _, box_h) in enumerate(prepared):
            r = idx // per_row
            row_heights[r] = max(row_heights.get(r, 0), box_h)

        row_y: dict[int, int] = {}
        cur_y = margin_y
        max_row = (len(prepared) - 1) // per_row
        for r in range(max_row + 1):
            row_y[r] = cur_y
            cur_y += row_heights[r] + gap_y

        boxes = []
        pos: dict[str, tuple[int, int, int, int]] = {}
        for idx, (tname, col_labels, box_h) in enumerate(prepared):
            r = idx // per_row
            c = idx % per_row
            x = margin_x + c * (box_w + gap_x)
            y = row_y[r]
            boxes.append((tname, x, y, col_labels))
            pos[tname] = (x, y, box_w, box_h)

        arrows = []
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
            x1, y1, w1, h1 = pos[ft]
            x2, y2, w2, h2 = pos[tt]
            offset = ((idx % 3) - 1) * 10
            cy1 = y1 + min(h1 - 14, 48 + idx * 4)
            cy2 = y2 + min(h2 - 14, 48 + idx * 4)
            if abs(y1 - y2) <= 20:
                if x1 > x2:
                    sx, ex = x1, x2 + w2
                elif x1 < x2:
                    sx, ex = x1 + w1, x2
                else:
                    sx, ex = x1 + w1 // 2, x2 + w2 // 2
                mx = (sx + ex) / 2
                d = f"M{sx} {cy1} C{mx} {cy1 + offset}, {mx} {cy2 - offset}, {ex} {cy2}"
                lx, ly = mx, (cy1 + cy2) / 2
            else:
                sx = x1 + w1 // 2 + offset
                ex = x2 + w2 // 2 + offset
                sy = y1 if y1 > y2 else y1 + h1
                ey = y2 + h2 if y1 > y2 else y2
                my = (sy + ey) / 2
                d = f"M{sx} {sy} C{sx} {my}, {ex} {my}, {ex} {ey}"
                lx, ly = (sx + ex) / 2, my
            tip = html.escape(f"{ft}.{fc} → {tt}.{tc}")
            stroke_col = "#7c3aed" if is_composite else "#557ba7"
            marker_ref = "url(#arr-comp)" if is_composite else "url(#arr)"
            arrows.append(
                f'<path d="{d}" fill="none" stroke="{stroke_col}" stroke-width="2" marker-end="{marker_ref}"><title>{tip}</title></path>'
            )
            if is_composite:
                badge_txt = f"BİLEŞİK ({len(f_cols)})"
                bw = 74
                bh = 16
                bx = lx - bw / 2
                by = ly - bh / 2
                arrows.append(
                    f'<g><rect x="{bx:.1f}" y="{by:.1f}" width="{bw}" height="{bh}" rx="8" fill="#ede9fe" stroke="#7c3aed" stroke-width="1"/>'
                    f'<text x="{lx:.1f}" y="{ly + 3.5:.1f}" text-anchor="middle" font-size="9" font-weight="700" fill="#5b21b6">{badge_txt}</text>'
                    f'<title>{tip}</title></g>'
                )

        cols_used = min(per_row, len(prepared))
        view_w = max(520, margin_x * 2 + cols_used * box_w + max(0, cols_used - 1) * gap_x)
        view_h = max(170, cur_y - gap_y + 24)

    svg_boxes = []
    for name, x, y, cols in boxes:
        w = box_w
        h = 38 + max(1, len(cols)) * 19
        stroke = "#205bb0" if name in hi else "#a8bdd5"
        header_bg = "#d2e5fb" if name in hi else "#e8f1fb"
        col_texts = "".join(
            f'<text x="{x + 10}" y="{y + 46 + i * 19}" font-family="monospace" font-size="11" fill="#344c66">{html.escape(c[:26])}</text>'
            for i, c in enumerate(cols)
        )
        svg_boxes.append(
            f'<g><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" fill="#fff" stroke="{stroke}" stroke-width="2"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="28" rx="7" fill="{header_bg}"/>'
            f'<text x="{x + 10}" y="{y + 19}" font-weight="700" font-size="12" fill="#192b42">{html.escape(name[:24])}</text>{col_texts}</g>'
        )

    return (
        f'<svg viewBox="0 0 {view_w} {view_h}" style="width:100%;height:auto;background:#f7f9fc;border:1px solid #dce4ed;border-radius:10px">'
        '<defs><marker id="arr" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto">'
        '<path d="M0 0L6 3L0 6" fill="none" stroke="#557ba7"/></marker>'
        '<marker id="arr-comp" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto">'
        '<path d="M0 0L6 3L0 6" fill="none" stroke="#7c3aed"/></marker></defs>'
        + "".join(arrows)
        + "".join(svg_boxes)
        + "</svg>"
    )
