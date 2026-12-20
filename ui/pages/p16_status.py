"""16 · Sistem Durumu sayfası."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from sqldene import bellek_yonetimi as management, calisma_zamani as runtime, geri_bildirim as feedback, yapilandirma as config
from ui.state import active_dsn, init_state, page_header


def system_status() -> None:
    page_header("16", "Sistem Durumu", "Çalışma sözleşmesi, servis bağlantıları, geri bildirim ve oturum yönetimi.")
    dsn = active_dsn()
    services = runtime.check_services(dsn=dsn)
    mem = management.memory_status()
    fb = feedback.feedback_stats()
    active_model = st.session_state.get("active_model", runtime.DEFAULT_MODEL)
    active_schema = st.session_state.get("active_schema", "lab")
    db_desc = f"Dış PostgreSQL ({active_schema} şeması)" if dsn else f"PostgreSQL 16 ({active_schema} şeması, port 55432)"
    st.table(pd.DataFrame([
        {"Parametre": "Aktif Üretken Model", "Değer": f"{active_model} (Ollama, API anahtarı yok · ADR-001)"},
        {"Parametre": "Aktif Veritabanı Şeması", "Değer": db_desc},
        {"Parametre": "Ollama Bağlantısı", "Değer": "Açık" if services["ollama"] else "Kapalı (Demo yedeği aktif)"},
        {"Parametre": "PostgreSQL Bağlantısı", "Değer": "Açık" if services["postgres"] else "Kapalı (Demo yedeği aktif)"},
        {"Parametre": "Yerel E5 Modeli (RAG-02)", "Değer": "Mevcut (models/multilingual-e5-small)" if services["e5_local"] else "Yok (Trigram RRF aktif)"},
        {
            "Parametre": "Deneysel MeMo Modülü",
            "Değer": (
                "Hazır (ENABLE_EXPERIMENTAL_MEMO=true)"
                if (config.is_experimental_memo_enabled() and mem["adapter_ready"])
                else (
                    "Açık · Adapter bulunamadı"
                    if config.is_experimental_memo_enabled()
                    else "Devre dışı (ENABLE_EXPERIMENTAL_MEMO=false)"
                )
            ),
        },
        {"Parametre": "Geri Bildirim Havuzu", "Değer": f"{fb['total']} kayıt (👍 {fb['correct']} · 👎 {fb['incorrect']})"},
        {"Parametre": "Sorgu Güvenlik Kapısı", "Değer": "SQLGlot + SQLite mode=ro + Tam Manuel Onay"},
    ]))
    if st.button("Oturumu Sıfırla"):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        init_state()
        st.rerun()
