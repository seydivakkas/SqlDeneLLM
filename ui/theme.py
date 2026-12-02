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


def fk_graph_svg(highlight_tables: list[str] | None = None) -> str:
    """4 tablolu lab şemasının (customers, orders, order_items, products) SVG FK grafını üretir."""
    hi = set(highlight_tables or [])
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
    svg_boxes = []
    for name, x, y, cols in boxes:
        w = 165
        h = 38 + len(cols) * 20
        stroke = "#205bb0" if name in hi else "#a8bdd5"
        header_bg = "#d2e5fb" if name in hi else "#e8f1fb"
        col_texts = "".join(
            f'<text x="{x + 10}" y="{y + 48 + i * 20}" font-family="monospace" font-size="11" fill="#344c66">{html.escape(c)}</text>'
            for i, c in enumerate(cols)
        )
        svg_boxes.append(
            f'<g><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" fill="#fff" stroke="{stroke}" stroke-width="2"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="28" rx="7" fill="{header_bg}"/>'
            f'<text x="{x + 10}" y="{y + 19}" font-weight="700" font-size="12" fill="#192b42">{name}</text>{col_texts}</g>'
        )

    return (
        '<svg viewBox="0 0 830 190" style="width:100%;height:auto;background:#f7f9fc;border:1px solid #dce4ed;border-radius:10px">'
        '<defs><marker id="arr" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto">'
        '<path d="M0 0L6 3L0 6" fill="none" stroke="#557ba7"/></marker></defs>'
        + "".join(arrows)
        + "".join(svg_boxes)
        + "</svg>"
    )
