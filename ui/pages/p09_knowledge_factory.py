"""09 · Knowledge Dataset Factory sayfası."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from sqldene import bilgi_tabani as knowledge, calisma_zamani as runtime, profiller as profiles
from sqldene.veri_yukleme import bilgi_fabrikasi as knowledge_factory
from ui.components.knowledge_editors import render_custom_profile_tabs
from ui.state import active_dsn, page_header


def knowledge_factory_page() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    page_header("09", "Knowledge Dataset Factory (L2)", f"Aktif Şema: `{active_schema}` · Bilgi veri setleri ve izole şema profili.")

    if active_schema != "lab":
        cat = runtime.live_catalog(dsn=active_dsn(), schema=active_schema)
        prof = profiles.ensure_profile_from_catalog(active_schema, cat)
        render_custom_profile_tabs(active_schema, cat, prof)
        return

    st.info(
        "`lab` şeması 40 Gold SQL ve 100 senaryo benchmark verisini korumak için salt okunurdur. "
        "Tam Ekle / Düzenle / Sil / Yenile yönetimi için sol menüden `hr_demo` veya kendi yüklediğiniz bir şemayı seçin."
    )
    st.dataframe(pd.DataFrame(knowledge_factory.dataset_inventory()), width="stretch", hide_index=True)

    tab1, tab2, tab3 = st.tabs(["30 İş Kuralı", "200 Türkçe Kavram", "60 Few-Shot SQL"])
    with tab1:
        st.dataframe(pd.DataFrame(knowledge.load_json("catalog.json")["business_rules"]), width="stretch", hide_index=True)
    with tab2:
        st.dataframe(pd.DataFrame(knowledge.synonyms()), width="stretch", hide_index=True)
    with tab3:
        st.dataframe(pd.DataFrame(knowledge.few_shots()), width="stretch", hide_index=True)
