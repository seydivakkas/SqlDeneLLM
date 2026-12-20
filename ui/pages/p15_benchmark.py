"""15 · Benchmark ve 100 Sorgu Test Lab sayfası."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from arayuz import kanit as evidence
from kiyaslama import senaryolar_40 as cases, senaryolar_100 as scenarios_100
from sqldene import bilgi_tabani as knowledge
from ui.state import page_header


def benchmark_lab() -> None:
    page_header("15", "Benchmark ve 100 Sorgu Test Lab (L8–L9)", "40 Gold SQL, yerel kanıt raporları ve Q001–Q100 senaryo kayıt defteri.")
    local_rep = evidence.load_local()
    if local_rep:
        st.subheader("Yerel Benchmark Raporu (outputs/benchmark/summary.json)")
        st.json(evidence.summary(local_rep))
    else:
        st.info("Henüz yerel benchmark raporu üretilmemiş.")

    t1, t2 = st.tabs(["100 Senaryo (Q001–Q100)", "40 Gold SQL + Oracle"])
    with t1:
        all_100 = scenarios_100.scenarios_100()
        status_filter = st.selectbox("Beklenen Durum", ["ALL"] + sorted({s["expected_status"] for s in all_100}))
        search = st.text_input("Senaryo Ara", placeholder="Q033, Trabzon, sil...")
        filtered = [
            s for s in all_100
            if (status_filter == "ALL" or s["expected_status"] == status_filter)
            and knowledge.normalized(search) in knowledge.normalized(f"{s['id']} {s['question']} {s['category']}")
        ]
        st.dataframe(
            pd.DataFrame([{"ID": s["id"], "Kategori": s["category"], "Soru": s["question"], "Beklenen": s["expected_status"], "Rota": s["expected_route"]} for s in filtered]),
            width="stretch", hide_index=True,
        )
    with t2:
        st.dataframe(
            pd.DataFrame([{"ID": c["id"], "Kategori": c["category"], "Soru": c["question"], "Sıralı": c["ordered"]} for c in cases.cases()]),
            width="stretch", hide_index=True,
        )
