"""01 · Genel Bakış sayfası."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from sqldene import calisma_zamani as runtime, rag_motoru as rag
from sqldene.veri_yukleme import kesif as discovery
from ui import cache as ui_cache
from ui.components.rag_panel import render_live_rag_telemetry
from ui.state import active_dsn, go, page_header, progress_count


def overview() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    active_model = st.session_state.get("active_model", runtime.DEFAULT_MODEL)
    active_cat = ui_cache.cached_live_catalog(dsn=active_dsn(), schema=active_schema)
    sample_qs = rag.sample_questions_for_catalog(active_cat)
    if st.session_state.get("last_overview_schema") != active_schema:
        st.session_state.last_overview_schema = active_schema
        st.session_state.question = sample_qs[0]
        st.session_state.overview_rag_cache = None
    page_header("01", "Genel Bakış", "Hızlı Türkçe Text-to-SQL sorgulama ve tüm sistem özeti.")

    with st.container(border=True):
        st.subheader("💬 Hızlı Türkçe Soru → SQL")
        quick_q = st.text_input("Veritabanına Türkçe sorunuzu yazın:", value=st.session_state.question, key="overview_quick_q", placeholder=f"Örn: {sample_qs[0]}")
        qb1, qb2, qb3 = st.columns([2, 1, 1])
        if qb1.button(f"SQL Üret ve Önizle ({active_model}) →", type="primary", key="overview_go_sql"):
            st.session_state.question = quick_q
            st.session_state.auto_preview_trigger = True
            go("12 · Türkçe Sorgu Laboratuvarı")
        if qb2.button("Tam Sorgu Laboratuvarına Git", key="overview_open_lab"):
            st.session_state.question = quick_q
            go("12 · Türkçe Sorgu Laboratuvarı")
        rag_clicked = qb3.button("🔍 RAG Önizle", key="overview_preview_rag")

        rag_sig = (active_schema, quick_q.strip())
        cached_ov = st.session_state.get("overview_rag_cache")
        user_edited_q = bool(quick_q.strip()) and quick_q.strip() != str(st.session_state.get("question") or "").strip()
        if (rag_clicked or user_edited_q) and quick_q.strip():
            if not cached_ov or cached_ov.get("sig") != rag_sig:
                ctx = rag.retrieve(quick_q, live_schema=active_cat, hybrid=ui_cache.get_shared_hybrid(), mode="E1")
                cached_ov = {"sig": rag_sig, "ctx": ctx}
                st.session_state.overview_rag_cache = cached_ov
            st.session_state.question = quick_q
        if cached_ov and cached_ov.get("sig") == rag_sig:
            render_live_rag_telemetry(cached_ov["ctx"], "E1")

    tbl_count = len(active_cat.get("tables", {}))
    col_count = sum(len(t.get("columns", {})) for t in active_cat.get("tables", {}).values())
    fk_count = len(active_cat.get("foreign_keys", []))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Aktif Şema", active_schema)
    c2.metric("Hedef Tablo", tbl_count)
    c3.metric("Toplam Sütun", col_count)
    c4.metric("Sorgu Sonucu", 1 if st.session_state.last_result else 0)

    prog = progress_count()
    st.subheader("Veri Hazırlama İlerlemesi (L0–L1)")
    st.progress(prog / 6.0, text=f"{prog} / 6 adım tamamlandı")

    col_a, col_b = st.columns(2)
    if col_a.button("Örnek Klasörle Başla", type="primary"):
        go("02 · Veri Kaynakları")
    if col_b.button("Hazır Örnekle Hızlı Başlat (Q033)"):
        st.session_state.files = discovery.sample_company_files()
        for flag in ["selected", "scanned", "cleaned", "trim", "mapped", "related", "imported"]:
            st.session_state[flag] = True
        st.session_state.question = "2026-04 döneminde ciroya göre ilk 3 müşteriyi göster."
        go("12 · Türkçe Sorgu Laboratuvarı")

    st.subheader("Sabit (FROZEN) Mimari Sözleşmesi")
    st.table(pd.DataFrame([
        {"Bileşen": "Üretken Model (LLM)", "Karar": f"{active_model} (Yerel Ollama, API anahtarı yok)"},
        {"Bileşen": "Veritabanı", "Karar": f"PostgreSQL 16 ({active_schema} şeması: {tbl_count} tablo, {col_count} sütun, {fk_count} FK)"},
        {"Bileşen": "RAG-01", "Karar": "Schema Linking (Türkçe ek kırpma + kavram eşleme)"},
        {"Bileşen": "RAG-02", "Karar": "Hybrid Retrieval (BM25 + yerel E5 / Trigram + RRF)"},
        {"Bileşen": "RAG-03", "Karar": "Foreign Key Graph (BFS JOIN yolu)"},
        {"Bileşen": "RAG-04", "Karar": "Few-Shot Retrieval (60 SQL örneği + özel şema havuzu)"},
        {"Bileşen": "Bilgi Grafı (Graph RAG)", "Karar": "Deneysel saf Python çok-tipli PPR yayılımı (doğruluk katkısı henüz ölçülmedi)"},
    ]))

    with st.expander("🎬 Proje Tanıtım ve 16 Sayfa Sunum Rehberi", expanded=False):
        tanitim_path = rag.ROOT_DIR / "docs" / "tanitim" / "index.html"
        docx_path = rag.ROOT_DIR / "docs" / "tanitim" / "TRSQL_Studio_Proje_Tanitim_ve_Arayuz_Kilavuzu.docx"
        dl1, dl2 = st.columns(2)
        if tanitim_path.exists():
            dl1.download_button("📥 İnteraktif Sunum (.html)", data=tanitim_path.read_bytes(), file_name="TRSQL_Studio_Tanitim_Sunum.html", mime="text/html", key="download_tanitim_html", width="stretch")
        if docx_path.exists():
            dl2.download_button("📘 Ekran Görüntülü Kılavuz (.docx)", data=docx_path.read_bytes(), file_name="TRSQL_Studio_Proje_Tanitim_ve_Arayuz_Kilavuzu.docx", mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document", key="download_tanitim_docx", width="stretch")
        st.dataframe(pd.DataFrame([
            {"Sayfa": "01 · Genel Bakış", "Katman": "Genel", "İşlev": "Hızlı soru → SQL önizleme, canlı RAG telemetrisi ve mimari özeti"},
            {"Sayfa": "02 · Veri Kaynakları", "Katman": "Veri Hazırlama", "İşlev": "CSV/TSV/Excel/JSON veya klasörden güvenli PostgreSQL yükleme"},
            {"Sayfa": "03 · Dosya Keşfi", "Katman": "Veri Hazırlama", "İşlev": "Satır/sütun keşfi, kodlama/ayraç algılama ve örnek şirket verisi"},
            {"Sayfa": "04 · Veri Önizleme", "Katman": "Veri Hazırlama", "İşlev": "Ham tablo satırları, boş değer oranı ve sütun istatistikleri"},
            {"Sayfa": "05 · Veri Temizleme", "Katman": "Veri Hazırlama", "İşlev": "Boşluk kırpma, yinelenen sütun adlarını tekilleştirme"},
            {"Sayfa": "06 · Şema Eşleme", "Katman": "Veri Hazırlama", "İşlev": "Beyaz listeli PostgreSQL veri tipi ve tekil/bileşik PK seçimi"},
            {"Sayfa": "07 · Tablo İlişkileri", "Katman": "Veri Hazırlama", "İşlev": "Otomatik/manuel FK tanımlama ve dinamik ER diyagramı"},
            {"Sayfa": "08 · PostgreSQL Veri Merkezi", "Katman": "Veri Zekâsı", "İşlev": "Canlı şema/tablo tarayıcı ve PK/FK bütünlük denetimi"},
            {"Sayfa": "09 · Knowledge Dataset Factory", "Katman": "Veri Zekâsı", "İşlev": "Otomatik profil, eşanlamlı, onaylı KPI, kural ve few-shot üretimi"},
            {"Sayfa": "10 · RAG Bilgi Merkezi", "Katman": "Veri Zekâsı", "İşlev": "RAG-01 eşleme, BM25+E5+RRF skorları ve Bilgi Grafı inceleme"},
            {"Sayfa": "11 · İş Kuralları ve Context Builder 2.0", "Katman": "Veri Zekâsı", "İşlev": "Onaylı iş kuralları, semantik KPI'lar, CB01–CB12 ve deneysel MeMo bayrağı"},
            {"Sayfa": "12 · Türkçe Sorgu Laboratuvarı", "Katman": "Sorgu & Analiz", "İşlev": "Netleştirme kartı, 3 turlu takip, E0/E1 karşılaştırma ve onaylı çalıştırma"},
            {"Sayfa": "13 · Sorgu Akışı (L0–L9)", "Katman": "Sorgu & Analiz", "İşlev": "24 durumlu Türkçe durum makinesi geçişleri ve yürütme kanıtları"},
            {"Sayfa": "14 · Analiz ve Raporlar", "Katman": "Sorgu & Analiz", "İşlev": "Dinamik Plotly grafikleri, Türkçe yorum, CSV/SQL ve PDF raporu"},
            {"Sayfa": "15 · Benchmark ve 100 Sorgu Test Lab", "Katman": "Geliştirici", "İşlev": "40 Altın SQL + Oracle, 100 senaryo, 12 varyant ve ablasyon testi"},
            {"Sayfa": "16 · Sistem Durumu", "Katman": "Geliştirici", "İşlev": "PostgreSQL, Ollama, yerel E5 ve deneysel MeMo bayrak kontrolleri"},
        ]), width="stretch", hide_index=True)
