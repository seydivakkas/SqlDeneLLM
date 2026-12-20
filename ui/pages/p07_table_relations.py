"""07 · Tablo İlişkileri sayfası."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from arayuz import tema as theme
from sqldene import calisma_zamani as runtime
from sqldene.veri_yukleme import esleyici as mapper
from ui.components.staged_import import render_staged_fk_editor
from ui.state import active_dsn, go, page_header


def table_relations() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    dsn = active_dsn()
    staged = st.session_state.get("staged_import")
    has_staged = bool(staged and staged.get("tables"))

    if has_staged and staged is not None:
        target_schema = staged["schema"]
        page_header("07", "Tablo İlişkileri", f"`{target_schema}` için hazırlanan tabloların Primary Key benzersizliği ve Foreign Key bütünlük doğrulaması.")
        st.info(f"`{target_schema}` veri aktarımı için PK/FK önizleme ve ilişki onay ekranı.")
        det_fks = staged.get("detected_fks", [])
        current_fks = list(staged.get("approved_fks") or []) if "approved_fks" in staged else list(det_fks)
        staged_cat = mapper.build_staged_catalog(target_schema, staged["tables"], pk_overrides=staged.get("pk_overrides"), fks=current_fks, type_overrides=staged.get("type_overrides"))
        st.markdown(theme.fk_graph_svg(catalog_data=staged_cat), unsafe_allow_html=True)
        integrity = mapper.validate_integrity(fixture=staged["tables"], schema=None, dsn=dsn, pk_overrides=staged.get("pk_overrides"), approved_fks=current_fks)
    else:
        active_cat = runtime.live_catalog(dsn=dsn, schema=active_schema)
        page_header("07", "Tablo İlişkileri", f"`{active_schema}` şeması için canlı Primary Key benzersizliği ve Foreign Key referans bütünlüğü doğrulaması.")
        st.markdown(theme.fk_graph_svg(catalog_data=active_cat), unsafe_allow_html=True)
        mem_fixture: dict[str, Any] | None = None
        if st.session_state.get("files") and any("df" in f for f in st.session_state["files"]):
            mem_fixture = {str(f.get("table") or f.get("name")): f["df"] for f in st.session_state["files"] if "df" in f}
        elif not active_cat.get("is_live") and active_schema == "lab":
            mem_fixture = runtime.DEMO_FIXTURE
        integrity = mapper.validate_integrity(fixture=mem_fixture, schema=active_schema if active_cat.get("is_live") else None, dsn=dsn)

    if integrity.get("all_valid"):
        st.success(f"`{integrity.get('schema', active_schema)}` şemasındaki tüm PK ve FK kısıtları doğrulandı ({integrity.get('source', 'canlı')}).")
    elif integrity.get("tables"):
        st.warning(f"`{integrity.get('schema', active_schema)}` şemasında bazı PK/FK kontrolleri uyarı verdi.")
    else:
        st.info(f"`{active_schema}` şemasında doğrulanacak tablo veya kısıt bulunamadı.")

    pk_rows, fk_rows = integrity.get("primary_keys", []), integrity.get("foreign_keys", [])
    c1, c2 = st.columns(2)
    with c1:
        st.subheader(f"Primary Key Benzersizliği ({len(pk_rows)})")
        if pk_rows:
            st.dataframe(pd.DataFrame([{"Tablo": p["table"], "PK Sütunu": ", ".join(p["columns"]), "Benzersiz / Toplam": p["ratio"], "Durum": "✅ Geçerli" if p["valid"] else "❌ Tekrar Var"} for p in pk_rows]), width="stretch", hide_index=True)
        else:
            st.caption("Bu şemada tanımlı Primary Key bulunamadı.")
    with c2:
        st.subheader(f"Foreign Key Bütünlüğü ({len(fk_rows)})")
        if fk_rows:
            st.dataframe(pd.DataFrame([{"Kaynak": f"{f['from_table']}.{f['from_column']}", "Hedef": f"{f['to_table']}.{f['to_column']}", "Eşleşen / Toplam": f["ratio"], "Durum": "✅ Geçerli" if f["valid"] else "❌ Yetim Kayıt"} for f in fk_rows]), width="stretch", hide_index=True)
        else:
            st.caption("Bu şemada tanımlı Foreign Key ilişkisi bulunmuyor.")

    with st.expander("Ham Bütünlük Raporu (JSON)", expanded=False):
        st.json(integrity)

    if has_staged and staged is not None:
        render_staged_fk_editor(staged)
    elif st.button("İlişkileri Onayla ve PostgreSQL'e Geç →", type="primary"):
        st.session_state.related = True
        go("08 · PostgreSQL Veri Merkezi")
