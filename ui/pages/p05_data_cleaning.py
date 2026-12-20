"""05 · Veri Temizleme sayfası."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from sqldene.veri_yukleme import temizleyici as cleaner
from ui.state import go, page_header


def data_cleaning() -> None:
    page_header("05", "Veri Temizleme", "Kaynak kayıtları ve iptal siparişleri silmeden güvenli dönüşümler uygulayın.")
    if not st.session_state.scanned:
        st.warning("Önce dosyaları keşfedin.")
        return
    trim = st.checkbox("Şehir ve metin baş/son boşluklarını temizle", value=st.session_state.trim)
    st.session_state.trim = trim
    plan = cleaner.preview_cleaning(st.session_state.files, trim_whitespace=trim)
    st.info(f"Tespit edilen boşluklu hücre sayısı: {plan['dirty_cells']} | İptal siparişler korunur.")
    if plan["examples"]:
        st.table(pd.DataFrame(plan["examples"]))
    if st.button("Dönüşüm Planını Onayla →", type="primary", disabled=not trim):
        st.session_state.files = cleaner.apply_cleaning(st.session_state.files, trim_whitespace=trim)
        st.session_state.cleaned = True
        go("06 · Şema Eşleme")
