"""04 · Veri Önizleme sayfası."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from sqldene.veri_yukleme import profilleyici as profiler
from ui.state import go, page_header


def data_preview() -> None:
    page_header("04", "Veri Önizleme", "Kaynak sütunları, çıkarılan veri tiplerini ve örnek kayıtları inceleyin.")
    if not st.session_state.scanned or not st.session_state.files:
        st.warning("Önce dosya keşfini tamamlayın.")
        return
    names = [f["path"] for f in st.session_state.files]
    idx = st.selectbox("Dosya Seçin", range(len(names)), format_func=lambda i: names[i])
    st.session_state.selected_file_idx = idx
    prof = profiler.profile_file(st.session_state.files[idx])
    st.dataframe(pd.DataFrame(prof["preview_rows"], columns=prof["cols"]), width="stretch", hide_index=True)
    st.subheader("Veri Profili")
    st.dataframe(pd.DataFrame(prof["profiles"]), width="stretch", hide_index=True)
    if st.button("Veri Temizlemeye Geç →", type="primary"):
        go("05 · Veri Temizleme")
