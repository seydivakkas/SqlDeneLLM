"""03 · Dosya Keşfi sayfası."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from ui.state import go, page_header


def file_discovery() -> None:
    page_header("03", "Dosya Keşfi", "Klasördeki dosyaları, biçimleri ve satır sayılarını inceleyin.")
    if not st.session_state.scanned:
        st.warning("Önce '02 · Veri Kaynakları' ekranından örnek klasörü seçip tarayın.")
        return
    df = pd.DataFrame([
        {"Dosya": f["path"], "Biçim": f["ext"], "Satır Sayısı": f["row_count"], "Sütun Sayısı": len(f["cols"])}
        for f in st.session_state.files
    ])
    st.dataframe(df, width="stretch", hide_index=True)
    if st.button("Veri Önizlemesine Geç →", type="primary"):
        go("04 · Veri Önizleme")
