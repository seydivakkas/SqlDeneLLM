"""TRSQL Studio — 16 Sayfalı Birleşik Streamlit Arayüzü."""

from __future__ import annotations

import json
import time
from typing import Any, Callable

import pandas as pd
import streamlit as st

from kiyaslama import senaryolar_40 as cases, senaryolar_100 as scenarios_100
from sqldene import (
    veri_setleri as datasets,
    geri_bildirim as feedback,
    iliski_grafi as fk_graph,
    bilgi_tabani as knowledge,
    konusma_baglami as conv_ctx,
    bellek_yonetimi as management,
    profiller as profiles,
    rag_motoru as rag,
    sonuc_zekasi as result_intel,
    yonlendirici as router,
    kural_denetcisi as rule_linter,
    calisma_zamani as runtime,
    sorgu_gecmisi as query_hist,
    zaman_cozumleyici as temporal,
)
from sqldene.soru_anlama import soru_tamamlama
from sqldene.veri_yukleme import temizleyici as cleaner, kesif as discovery, bilgi_fabrikasi as knowledge_factory, yukleyici as loader, esleyici as mapper, profilleyici as profiler
from arayuz import kanit as evidence, tema as theme

PAGE_GROUPS: list[tuple[str, list[str]]] = [
    ("GENEL", ["01 · Genel Bakış"]),
    (
        "VERİ HAZIRLAMA (L0–L1)",
        [
            "02 · Veri Kaynakları",
            "03 · Dosya Keşfi",
            "04 · Veri Önizleme",
            "05 · Veri Temizleme",
            "06 · Şema Eşleme",
            "07 · Tablo İlişkileri",
        ],
    ),
    (
        "VERİ ZEKÂSI (L1–L5)",
        [
            "08 · PostgreSQL Veri Merkezi",
            "09 · Knowledge Dataset Factory",
            "10 · RAG Bilgi Merkezi",
            "11 · MeMo ve Context Builder 2.0",
        ],
    ),
    (
        "SORGU VE ANALİZ (L6–L9)",
        [
            "12 · Türkçe Sorgu Laboratuvarı",
            "13 · Sorgu Akışı (L0–L9)",
            "14 · Analiz ve Raporlar",
        ],
    ),
    (
        "GELİŞTİRİCİ (L8–L9)",
        [
            "15 · Benchmark ve 100 Sorgu Test Lab",
            "16 · Sistem Durumu",
        ],
    ),
]


def init_state() -> None:
    """Oturum durumunu varsayılan değerlerle başlatır."""
    defaults: dict[str, Any] = {
        "page": "01 · Genel Bakış",
        "active_dsn": "",
        "active_schema": "lab",
        "active_model": runtime.DEFAULT_MODEL,
        "selected": False,
        "scanned": False,
        "cleaned": False,
        "trim": True,
        "mapped": False,
        "related": False,
        "imported": False,
        "files": [],
        "selected_file_idx": 0,
        "question": "2026-04 döneminde ciroya göre ilk 3 müşteriyi göster.",
        "mode": "E1",
        "router_mode": "auto",
        "rag_question": "2026-04 döneminde ciroya göre ilk 3 müşteriyi göster.",
        "pending_sql": None,
        "pending_ctx": None,
        "pending_gate": None,
        "last_result": None,
        "last_sql": None,
        "last_question": None,
        "last_chart": "bar",
        "demo_regression": None,
        "query_history": [],
        "favorites": [],
        "sql_explanation": None,
        "sql_editor_rev": 0,
        "cross_query_enabled": False,
        "cross_selected_schemas": [],
        "followup_enabled": True,
        "conversation_turns": [],
        "last_resolved_question": "",
        "require_approval": True,
        "last_scope_key": "",
        "confirm_clear_history": False,
        "pending_clarification": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def sync_session_isolation(state: Any) -> dict[str, bool]:
    """Aktif şema, DSN veya model değiştiğinde bayat oturum durumunu izole edip sıfırlar."""
    schema = str(state.get("active_schema", "lab") or "lab")
    dsn = str(state.get("active_dsn", "") or "").strip()
    model = str(state.get("active_model", runtime.DEFAULT_MODEL) or runtime.DEFAULT_MODEL)
    prev = state.get("_session_isolation_sig")
    curr = (schema, dsn, model)
    if prev is None:
        state["_session_isolation_sig"] = curr
        return {"scope_reset": False, "model_reset": False}

    prev_schema, prev_dsn, prev_model = prev
    scope_changed = (schema != prev_schema) or (dsn != prev_dsn)
    model_changed = model != prev_model
    state["_session_isolation_sig"] = curr

    if scope_changed:
        for key in (
            "pending_sql",
            "pending_ctx",
            "pending_gate",
            "pending_clarification",
            "last_result",
            "last_sql",
            "last_question",
            "sql_explanation",
        ):
            state[key] = None
        state["conversation_turns"] = []
        state["last_resolved_question"] = ""
        return {"scope_reset": True, "model_reset": False}

    if model_changed:
        for key in ("pending_sql", "pending_ctx", "pending_gate", "sql_explanation"):
            state[key] = None
        return {"scope_reset": False, "model_reset": True}

    return {"scope_reset": False, "model_reset": False}


def turkce_durum_etiketi(status: str | None) -> str:
    """Eski veya yeni sorgu durum kodunu Türkçe okunabilir etikete dönüştürür."""
    from sqldene import durum_makinesi as dm

    durum = dm.turkce_duruma_cevir(status)
    return f"{durum.value} — {dm.durum_aciklamasi(durum)}"


def _active_dsn() -> str | None:
    dsn = str(st.session_state.get("active_dsn", "") or "").strip()
    return dsn or None


def _progress_count() -> int:
    flags = ["selected", "scanned", "cleaned", "mapped", "related", "imported"]
    return sum(1 for f in flags if st.session_state.get(f))


def _go(page_name: str) -> None:
    """Sol menü widget'ıyla çakışmadan güvenli sayfa geçişi yapar."""
    st.session_state.pending_page = page_name
    st.rerun()


def _page_header(code: str, title: str, subtitle: str) -> None:
    st.markdown(f'<div class="trsql-eyebrow">TRSQL STUDIO / {code}</div>', unsafe_allow_html=True)
    st.title(title)
    st.caption(subtitle)


def overview() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    active_model = st.session_state.get("active_model", runtime.DEFAULT_MODEL)
    active_cat = runtime.live_catalog(dsn=_active_dsn(), schema=active_schema)
    sample_qs = rag.sample_questions_for_catalog(active_cat)
    if st.session_state.get("last_overview_schema") != active_schema:
        st.session_state.last_overview_schema = active_schema
        st.session_state.question = sample_qs[0]
    _page_header("01", "Genel Bakış", "Hızlı Türkçe Text-to-SQL sorgulama ve tüm sistem özeti.")

    # Açılış sayfasında doğrudan görünen canlı Text-to-SQL alanı
    with st.container(border=True):
        st.subheader("💬 Hızlı Türkçe Soru → SQL")
        quick_q = st.text_input(
            "Veritabanına Türkçe sorunuzu yazın:",
            value=st.session_state.question,
            key="overview_quick_q",
            placeholder=f"Örn: {sample_qs[0]}",
        )
        qb1, qb2 = st.columns([2, 1])
        with qb1:
            if st.button(f"SQL Üret ve Önizle ({active_model}) →", type="primary", key="overview_go_sql"):
                st.session_state.question = quick_q
                st.session_state.auto_preview_trigger = True
                _go("12 · Türkçe Sorgu Laboratuvarı")
        with qb2:
            if st.button("Tam Sorgu Laboratuvarına Git", key="overview_open_lab"):
                st.session_state.question = quick_q
                _go("12 · Türkçe Sorgu Laboratuvarı")

        if quick_q.strip():
            preview_ctx = rag.retrieve(quick_q, live_schema=active_cat, mode="E1")
            _render_live_rag_telemetry(preview_ctx, "E1")

    tbl_count = len(active_cat.get("tables", {}))
    col_count = sum(len(t.get("columns", {})) for t in active_cat.get("tables", {}).values())
    fk_count = len(active_cat.get("foreign_keys", []))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Aktif Şema", active_schema)
    c2.metric("Hedef Tablo", tbl_count)
    c3.metric("Toplam Sütun", col_count)
    c4.metric("Sorgu Sonucu", 1 if st.session_state.last_result else 0)

    prog = _progress_count()
    st.subheader("Veri Hazırlama İlerlemesi (L0–L1)")
    st.progress(prog / 6.0, text=f"{prog} / 6 adım tamamlandı")

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("Örnek Klasörle Başla", type="primary"):
            _go("02 · Veri Kaynakları")
    with col_b:
        if st.button("Hazır Örnekle Hızlı Başlat (Q033)"):
            st.session_state.files = discovery.sample_company_files()
            for flag in ["selected", "scanned", "cleaned", "trim", "mapped", "related", "imported"]:
                st.session_state[flag] = True
            st.session_state.question = "2026-04 döneminde ciroya göre ilk 3 müşteriyi göster."
            _go("12 · Türkçe Sorgu Laboratuvarı")

    st.subheader("Sabit (FROZEN) Mimari Sözleşmesi")
    st.table(pd.DataFrame([
        {"Bileşen": "Üretken Model (LLM)", "Karar": f"{active_model} (Yerel Ollama, API anahtarı yok)"},
        {"Bileşen": "Veritabanı", "Karar": f"PostgreSQL 16 ({active_schema} şeması: {tbl_count} tablo, {col_count} sütun, {fk_count} FK)"},
        {"Bileşen": "RAG-01", "Karar": "Schema Linking (Türkçe ek kırpma + kavram eşleme)"},
        {"Bileşen": "RAG-02", "Karar": "Hybrid Retrieval (BM25 + yerel E5 / Trigram + RRF)"},
        {"Bileşen": "RAG-03", "Karar": "Foreign Key Graph (BFS JOIN yolu)"},
        {"Bileşen": "RAG-04", "Karar": "Few-Shot Retrieval (60 SQL örneği + özel şema havuzu)"},
        {"Bileşen": "Bilgi Grafı (Graph RAG)", "Karar": "Saf Python çok-tipli PPR yayılımı (<5 ms, sıfır dış servis)"},
    ]))

    with st.expander("🎬 Proje Tanıtım ve 16 Sayfa Sunum Rehberi", expanded=False):
        st.caption("Tüm 16 sayfanın işlevlerini katmanlara göre inceleyebilir veya bağımsız interaktif sunum (.html) ile ekran görüntülü tanıtım kılavuzunu (.docx) indirebilirsiniz.")
        tanitim_path = runtime.ROOT_DIR / "docs" / "tanitim" / "index.html"
        docx_path = runtime.ROOT_DIR / "docs" / "tanitim" / "TRSQL_Studio_Proje_Tanitim_ve_Arayuz_Kilavuzu.docx"
        dl1, dl2 = st.columns(2)
        if tanitim_path.exists():
            dl1.download_button(
                "📥 İnteraktif Sunum & Tanıtım Sayfasını İndir (.html)",
                data=tanitim_path.read_bytes(),
                file_name="TRSQL_Studio_Tanitim_Sunum.html",
                mime="text/html",
                key="download_tanitim_html",
                width="stretch",
            )
        if docx_path.exists():
            dl2.download_button(
                "📘 Ekran Görüntülü Tanıtım Kılavuzunu İndir (.docx)",
                data=docx_path.read_bytes(),
                file_name="TRSQL_Studio_Proje_Tanitim_ve_Arayuz_Kilavuzu.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                key="download_tanitim_docx",
                width="stretch",
            )
        rehber_rows = [
            {"Sayfa": "01 · Genel Bakış", "Katman": "Genel", "İşlev": "Hızlı soru → SQL önizleme, canlı RAG telemetrisi ve mimari özeti"},
            {"Sayfa": "02 · Veri Kaynakları", "Katman": "Veri Hazırlama", "İşlev": "CSV/TSV/Excel/JSON veya klasörden güvenli PostgreSQL yükleme"},
            {"Sayfa": "03 · Dosya Keşfi", "Katman": "Veri Hazırlama", "İşlev": "Satır/sütun keşfi, kodlama/ayraç algılama ve örnek şirket verisi"},
            {"Sayfa": "04 · Veri Önizleme", "Katman": "Veri Hazırlama", "İşlev": "Ham tablo satırları, boş değer oranı ve sütun istatistikleri"},
            {"Sayfa": "05 · Veri Temizleme", "Katman": "Veri Hazırlama", "İşlev": "Boşluk kırpma, yinelenen sütun adlarını (_2, _3) tekilleştirme"},
            {"Sayfa": "06 · Şema Eşleme", "Katman": "Veri Hazırlama", "İşlev": "Beyaz listeli PostgreSQL veri tipi ve tekil/bileşik PK seçimi"},
            {"Sayfa": "07 · Tablo İlişkileri", "Katman": "Veri Hazırlama", "İşlev": "Otomatik/manuel FK tanımlama ve ok etiketli dinamik ER diyagramı"},
            {"Sayfa": "08 · PostgreSQL Veri Merkezi", "Katman": "Veri Zekâsı", "İşlev": "Canlı şema/tablo tarayıcı ve PK/FK bütünlük denetimi"},
            {"Sayfa": "09 · Knowledge Dataset Factory", "Katman": "Veri Zekâsı", "İşlev": "Otomatik profil, eşanlamlı, onaylı KPI, kural ve few-shot üretimi"},
            {"Sayfa": "10 · RAG Bilgi Merkezi", "Katman": "Veri Zekâsı", "İşlev": "RAG-01 eşleme, BM25+E5+RRF skorları ve Bilgi Grafı (PPR) inceleme"},
            {"Sayfa": "11 · MeMo ve Context Builder 2.0", "Katman": "Veri Zekâsı", "İşlev": "Deneysel MeMo durumu ve CB01–CB12 bağlam bütçesi/çelişki izi"},
            {"Sayfa": "12 · Türkçe Sorgu Laboratuvarı", "Katman": "Sorgu & Analiz", "İşlev": "Netleştirme kartı, 3 turlu takip, E0/E1/E2 karşılaştırma ve onaylı çalıştırma"},
            {"Sayfa": "13 · Sorgu Akışı (L0–L9)", "Katman": "Sorgu & Analiz", "İşlev": "24 durumlu Türkçe durum makinesi geçişleri ve yürütme kanıtları"},
            {"Sayfa": "14 · Analiz ve Raporlar", "Katman": "Sorgu & Analiz", "İşlev": "Dinamik Plotly grafikleri, Türkçe yorum, CSV/SQL ve PDF raporu"},
            {"Sayfa": "15 · Benchmark ve 100 Sorgu Test Lab", "Katman": "Geliştirici", "İşlev": "40 Altın SQL + Oracle, 100 senaryo, 12 varyant ve ablasyon testi"},
            {"Sayfa": "16 · Sistem Durumu", "Katman": "Geliştirici", "İşlev": "PostgreSQL, Ollama, yerel E5 ve MeMo sağlık kontrolleri"},
        ]
        st.dataframe(pd.DataFrame(rehber_rows), width="stretch", hide_index=True)


def data_sources() -> None:
    _page_header("02", "Veri Kaynakları (F01)", "CSV, Excel (.xlsx), JSON dosyaları veya veri klasörlerinden yeni PostgreSQL şemaları oluşturun.")

    with st.container(border=True):
        st.subheader("📤 Dosya veya Klasörden Ön İncelemeli PostgreSQL Yükleme")
        ds_col1, ds_col2 = st.columns(2)
        target_schema = ds_col1.text_input("Hedef Yeni Şema Adı", value="ozel_veri", key="upload_schema_name")
        display_name = ds_col2.text_input("Veri Seti Görünen Adı", value="", placeholder="Örn: Hastane Klinik Verileri", key="upload_display_name")

        src_mode = st.radio(
            "Kaynak Türü",
            ["Dosya Yükle (CSV / Excel / JSON)", "Yerel Klasör Yükle"],
            horizontal=True,
            key="import_source_mode",
        )
        if src_mode == "Dosya Yükle (CSV / Excel / JSON)":
            uploaded = st.file_uploader(
                "Bir veya daha fazla CSV, TSV, Excel (.xlsx) veya JSON dosyası seçin",
                type=["csv", "tsv", "xlsx", "json"],
                accept_multiple_files=True,
            )
            if uploaded and st.button("🔍 Tipleri ve İlişkileri Keşfet (Önizle)", type="primary", key="stage_files_btn"):
                try:
                    dfs: dict[str, pd.DataFrame] = {}
                    for uf in uploaded:
                        parsed = loader.parse_uploaded_tables(uf.name, uf.getvalue())
                        for tname, df in parsed.items():
                            key_name = tname
                            idx_dup = 2
                            while key_name in dfs:
                                key_name = f"{tname}_{idx_dup}"
                                idx_dup += 1
                            dfs[key_name] = df
                    st.session_state.staged_import = {
                        "schema": loader.sanitize_identifier(target_schema, "ozel_veri"),
                        "display_name": display_name.strip() or target_schema.strip(),
                        "tables": dfs,
                        "detected_fks": loader.detect_foreign_keys(dfs),
                    }
                except Exception as exc:
                    st.error(f"Dosya ayrıştırma hatası: {exc}")
        else:
            imp_dir = st.text_input("Yüklenecek Klasör Yolu", placeholder=r"C:\Veriler\Klinik_Verileri", key="import_dir_input")
            if st.button("🔍 Klasörü Tara ve İlişkileri Keşfet", type="primary", key="stage_dir_btn") and imp_dir.strip():
                try:
                    dfs = loader.parse_directory_tables(imp_dir.strip())
                    st.session_state.staged_import = {
                        "schema": loader.sanitize_identifier(target_schema, "ozel_veri"),
                        "display_name": display_name.strip() or target_schema.strip(),
                        "tables": dfs,
                        "detected_fks": loader.detect_foreign_keys(dfs),
                    }
                except Exception as exc:
                    st.error(f"Klasör okuma hatası: {exc}")

        staged = st.session_state.get("staged_import")
        if staged and staged.get("tables"):
            st.divider()
            st.markdown(f"**Keşfedilen Tablolar (`{staged['schema']}`)**")
            staged_overrides = staged.get("type_overrides") or {}
            staged_pks = staged.get("pk_overrides") or {}
            tbl_summary = []
            for tname, df in staged["tables"].items():
                if tname in staged_pks:
                    pk_raw = staged_pks[tname]
                    pk_cols = pk_raw if isinstance(pk_raw, list) else ([pk_raw] if pk_raw else [])
                else:
                    pk_single = loader.detect_primary_key(tname, df)
                    pk_cols = [pk_single] if pk_single else []
                pk_label = ", ".join(pk_cols) if pk_cols else "—"
                col_types = ", ".join(
                    f"{c} ({staged_overrides.get(f'{tname}.{c}') or loader.infer_pg_type(df[c])})"
                    for c in list(df.columns)[:5]
                )
                if len(df.columns) > 5:
                    col_types += f" ... (+{len(df.columns) - 5})"
                tbl_summary.append({
                    "Tablo": tname,
                    "Satır": len(df),
                    "Sütun": len(df.columns),
                    "PK Adayı": pk_label,
                    "Örnek Tipler": col_types,
                })
            st.dataframe(pd.DataFrame(tbl_summary), width="stretch", hide_index=True)
            if staged_overrides or staged_pks:
                st.caption(
                    f"Özel şema tercihleri aktif: {len(staged_overrides)} sütun tipi, "
                    f"{len(staged_pks)} tablo PK ayarı."
                )
            sc1, sc2 = st.columns(2)
            with sc1:
                if st.button("🛠️ Sütun Tipleri & PK Düzenle (06 · Şema Eşleme)", key="edit_staged_types_btn"):
                    _go("06 · Şema Eşleme")
            with sc2:
                if st.button("🔗 İlişkileri Doğrula / Düzenle (07 · Tablo İlişkileri)", key="edit_staged_fks_btn"):
                    _go("07 · Tablo İlişkileri")

            det_fks = staged.get("detected_fks", [])
            has_approved_key = "approved_fks" in staged
            approved_list = staged.get("approved_fks") or []
            approved_set = {
                (fk["from_table"], fk["from_column"], fk["to_table"], fk["to_column"])
                for fk in approved_list
            }
            all_fks: list[dict[str, str]] = []
            seen_fk_keys: set[tuple[str, str, str, str]] = set()
            for fk in list(det_fks) + list(approved_list):
                k = (fk["from_table"], fk["from_column"], fk["to_table"], fk["to_column"])
                if k not in seen_fk_keys:
                    seen_fk_keys.add(k)
                    all_fks.append(fk)

            approved_fks: list[dict[str, str]] = []
            if all_fks:
                st.markdown("**Olası Tablo İlişkileri (Kullanıcı Onayı)**")
                fk_df = pd.DataFrame([
                    {
                        "Onayla": (
                            (fk["from_table"], fk["from_column"], fk["to_table"], fk["to_column"]) in approved_set
                            if has_approved_key
                            else True
                        ),
                        "Kaynak": f"{fk['from_table']}.{fk['from_column']}",
                        "Hedef": f"{fk['to_table']}.{fk['to_column']}",
                    }
                    for fk in all_fks
                ])
                edited_fks = st.data_editor(
                    fk_df,
                    disabled=["Kaynak", "Hedef"],
                    width="stretch",
                    hide_index=True,
                    key="staged_fk_editor",
                )
                for row, raw_fk in zip(edited_fks.to_dict("records"), all_fks):
                    if row.get("Onayla"):
                        approved_fks.append(raw_fk)
            else:
                st.caption("Otomatik FK ilişkisi tespit edilmedi; tablolar bağımsız olarak yüklenecek.")

            post_load_target = st.radio(
                "Yükleme sonrası açılacak ekran",
                [
                    "09 · Knowledge Dataset Factory (Sözlük & Kuralları Düzenle)",
                    "12 · Türkçe Sorgu Laboratuvarı",
                ],
                horizontal=True,
                key="post_load_target",
            )

            if st.button("✅ Onaylı Tablo ve İlişkileri PostgreSQL'e Yükle →", type="primary", key="commit_staged_pg"):
                try:
                    res = loader.load_dataframes_to_postgres(
                        staged["schema"],
                        staged["tables"],
                        dsn=_active_dsn(),
                        approved_fks=approved_fks,
                        column_type_overrides=staged.get("type_overrides"),
                        pk_overrides=staged.get("pk_overrides"),
                    )
                    datasets.register_dataset(res["schema"], display_name=staged.get("display_name", res["schema"]))
                    new_cat = runtime.live_catalog(dsn=_active_dsn(), schema=res["schema"])
                    draft_prof = profiles.ensure_profile_from_catalog(res["schema"], new_cat)
                    st.session_state.get("schema_type_overrides", {}).pop(staged["schema"], None)
                    st.session_state.pop("staged_import", None)
                    st.success(
                        f"`{res['schema']}` şeması PostgreSQL'de oluşturuldu ve bilgi tabanı profili taslağı hazırlandı! "
                        f"({len(res['tables'])} tablo, {len(res['foreign_keys'])} onaylı FK, "
                        f"{len(draft_prof.get('business_rules', []))} taslak iş kuralı, "
                        f"{len(draft_prof.get('few_shots', []))} few-shot örneği)"
                    )
                    st.session_state.pending_schema = res["schema"]
                    st.session_state.pending_sql = None
                    st.session_state.pending_ctx = None
                    st.session_state.question = f"{res['schema']} şemasındaki kayıt özetini göster."
                    if post_load_target.startswith("09"):
                        _go("09 · Knowledge Dataset Factory")
                    else:
                        _go("12 · Türkçe Sorgu Laboratuvarı")
                except Exception as exc:
                    st.error(f"PostgreSQL yükleme hatası: {exc}")

    with st.container(border=True):
        st.subheader("🧪 Hazır Örnek İK Veri Seti Üret ve PostgreSQL'e Yükle (`hr_demo`)")
        st.caption(
            "Satış dışındaki bir alanı denemek için `sample_datasets/ik_demo/` altına gerçek "
            "`departments.xlsx`, `employees.csv` ve `leaves.csv` dosyaları üretir ve PostgreSQL'de `hr_demo` şemasına aktarır."
        )
        if st.button("Örnek İK Veri Setini Üret, Yükle ve Sorgulamaya Geç →", type="primary", key="gen_load_hr"):
            try:
                hr = loader.generate_sample_hr_dataset(runtime.rag_motoru.ROOT_DIR / "sample_datasets" / "ik_demo")
                res = loader.load_dataframes_to_postgres("hr_demo", hr["tables"], dsn=_active_dsn())
                st.success(
                    f"`hr_demo` şeması hazır! Dosyalar: `{hr['dir']}` · "
                    f"{len(res['tables'])} tablo, {len(res['foreign_keys'])} FK."
                )
                st.session_state.pending_schema = "hr_demo"
                st.session_state.pending_sql = None
                st.session_state.pending_ctx = None
                st.session_state.question = "Departmanlara göre ortalama maaşı azalan sırada göster."
                _go("12 · Türkçe Sorgu Laboratuvarı")
            except Exception as exc:
                st.error(f"İK veri seti yüklenemedi: {exc}")

    st.divider()
    st.subheader("Klasik L0 Örnek Klasör Akışı (`lab` Satış Veri Seti)")
    folder_path = st.text_input("Yerel Klasör Yolu (opsiyonel)", placeholder=r"C:\Veriler\Sirket_Verileri")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Örnek Klasörü Seç (Şirket_Verileri/)"):
            st.session_state.files = discovery.sample_company_files()
            st.session_state.selected = True
            st.session_state.scanned = False
            st.success(f"{len(st.session_state.files)} örnek dosya seçildi.")
    with c2:
        if st.button("Yerel Klasörü Tara") and folder_path.strip():
            found = discovery.discover_directory(folder_path.strip())
            if found:
                st.session_state.files = found
                st.session_state.selected = True
                st.session_state.scanned = True
                st.success(f"{len(found)} dosya bulundu.")
            else:
                st.warning("Belirtilen klasörde desteklenen dosya bulunamadı.")

    if st.session_state.selected:
        if st.button("Dosyaları Keşfet →"):
            st.session_state.scanned = True
            _go("03 · Dosya Keşfi")


def file_discovery() -> None:
    _page_header("03", "Dosya Keşfi", "Klasördeki dosyaları, biçimleri ve satır sayılarını inceleyin.")
    if not st.session_state.scanned:
        st.warning("Önce '02 · Veri Kaynakları' ekranından örnek klasörü seçip tarayın.")
        return
    df = pd.DataFrame([
        {"Dosya": f["path"], "Biçim": f["ext"], "Satır Sayısı": f["row_count"], "Sütun Sayısı": len(f["cols"])}
        for f in st.session_state.files
    ])
    st.dataframe(df, width="stretch", hide_index=True)
    if st.button("Veri Önizlemesine Geç →", type="primary"):
        _go("04 · Veri Önizleme")


def data_preview() -> None:
    _page_header("04", "Veri Önizleme", "Kaynak sütunları, çıkarılan veri tiplerini ve örnek kayıtları inceleyin.")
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
        _go("05 · Veri Temizleme")


def data_cleaning() -> None:
    _page_header("05", "Veri Temizleme", "Kaynak kayıtları ve iptal siparişleri silmeden güvenli dönüşümler uygulayın.")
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
        _go("06 · Şema Eşleme")


def schema_mapping() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    dsn = _active_dsn()
    active_cat = runtime.live_catalog(dsn=dsn, schema=active_schema)
    staged = st.session_state.get("staged_import")
    has_staged = bool(staged and staged.get("tables"))
    target_schema = staged["schema"] if has_staged else active_schema

    _page_header(
        "06",
        "Şema Eşleme",
        f"`{target_schema}` şeması veya yüklenen dosyalar için düzenlenebilir kaynak sütun → PostgreSQL tip eşlemesi.",
    )

    if has_staged:
        st.info(
            f"`{target_schema}` için hazırlanan veri aktarımı aktif. Burada seçtiğiniz PostgreSQL sütun tipleri ve "
            "Birincil Anahtar (PK) seçimleri `02 · Veri Kaynakları` ve `07 · Tablo İlişkileri` adımlarına aktarılır."
        )
        existing_overrides = staged.get("type_overrides") or {}
        existing_pk_overrides = staged.get("pk_overrides")
    else:
        st.caption(
            f"`{target_schema}` canlı şeması veya seçili dosyalar için önizleme. Yeni veri aktarımında özel tip "
            "ve PK atamak için `02 · Veri Kaynakları` sayfasından dosya/klasör hazırlayabilirsiniz."
        )
        existing_overrides = (st.session_state.get("schema_type_overrides") or {}).get(target_schema, {})
        existing_pk_overrides = None

    rows = mapper.dynamic_mappings(
        files=st.session_state.get("files"),
        target_schema=target_schema,
        catalog_data=active_cat,
        staged_tables=(staged or {}).get("tables"),
        type_overrides=existing_overrides,
        pk_overrides=existing_pk_overrides,
    )
    type_options = list(dict.fromkeys(list(loader.ALLOWED_PG_TYPES) + [r["type"] for r in rows]))
    disabled_cols = ["source", "target", "role"] if has_staged else ["source", "target", "role", "pk"]
    edited_df = st.data_editor(
        pd.DataFrame(rows),
        disabled=disabled_cols,
        column_config={
            "source": st.column_config.TextColumn("Kaynak Sütun"),
            "target": st.column_config.TextColumn("Hedef Sütun"),
            "type": st.column_config.SelectboxColumn(
                "PostgreSQL Tipi",
                options=type_options,
                required=True,
            ),
            "pk": st.column_config.CheckboxColumn("PK"),
            "role": st.column_config.TextColumn("Rol"),
        },
        width="stretch",
        hide_index=True,
        key=f"schema_mapping_editor_{target_schema}",
    )

    def _save_overrides() -> tuple[dict[str, str], list[str]]:
        records = edited_df.to_dict("records")
        overrides = mapper.extract_type_overrides(records)
        st.session_state.setdefault("schema_type_overrides", {})[target_schema] = overrides
        pk_warnings: list[str] = []
        if has_staged and staged is not None:
            staged["type_overrides"] = overrides
            pk_overrides = mapper.extract_pk_overrides(records)
            staged["pk_overrides"] = pk_overrides
            staged["detected_fks"] = loader.detect_foreign_keys(staged["tables"], pk_overrides=pk_overrides)
            staged.pop("approved_fks", None)
            for tname, pk_val in pk_overrides.items():
                if pk_val and tname in staged["tables"]:
                    df_t = staged["tables"][tname]
                    raw_cols = pk_val if isinstance(pk_val, list) else [pk_val]
                    pk_cols = [c for c in raw_cols if c in df_t.columns]
                    if pk_cols:
                        if df_t[pk_cols].isna().any().any() or df_t.duplicated(subset=pk_cols).any():
                            pk_warnings.append(
                                f"`{tname}({', '.join(pk_cols)})` anahtarında NULL veya tekrarlayan satır var."
                            )
        return overrides, pk_warnings

    b1, b2, b3 = st.columns(3)
    with b1:
        if st.button("💾 Tip ve PK Eşlemelerini Kaydet", key="save_schema_mapping_btn"):
            saved, warns = _save_overrides()
            st.success(f"`{target_schema}` için {len(saved)} sütun ayarı kaydedildi.")
            for w in warns:
                st.warning(w)
    with b2:
        if st.button("🔄 Otomatik Değerlere Sıfırla", key="reset_schema_mapping_btn"):
            st.session_state.get("schema_type_overrides", {}).pop(target_schema, None)
            if has_staged and staged is not None:
                staged.pop("type_overrides", None)
                staged.pop("pk_overrides", None)
                staged.pop("approved_fks", None)
                staged["detected_fks"] = loader.detect_foreign_keys(staged["tables"])
            st.rerun()
    with b3:
        if st.button("Eşlemeleri Onayla →", type="primary", key="confirm_schema_mapping_btn"):
            _save_overrides()
            st.session_state.mapped = True
            _go("07 · Tablo İlişkileri")

    if has_staged:
        if st.button("📥 Veri Aktarımına Dön (PostgreSQL'e Yükle)", key="back_to_staged_import_btn"):
            _save_overrides()
            _go("02 · Veri Kaynakları")


def table_relations() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    dsn = _active_dsn()
    staged = st.session_state.get("staged_import")
    has_staged = bool(staged and staged.get("tables"))

    if has_staged and staged is not None:
        target_schema = staged["schema"]
        _page_header(
            "07",
            "Tablo İlişkileri",
            f"`{target_schema}` için hazırlanan tabloların Primary Key benzersizliği ve Foreign Key bütünlük doğrulaması.",
        )
        st.info(
            f"`{target_schema}` veri aktarımı için PK/FK önizleme ve ilişki onay ekranı. Onayladığınız veya manuel "
            "eklediğiniz FK ilişkileri PostgreSQL aktarımına doğrudan uygulanır."
        )
        det_fks = staged.get("detected_fks", [])
        has_approved_key = "approved_fks" in staged
        current_fks = list(staged.get("approved_fks") or []) if has_approved_key else list(det_fks)

        staged_cat = mapper.build_staged_catalog(
            target_schema,
            staged["tables"],
            pk_overrides=staged.get("pk_overrides"),
            fks=current_fks,
            type_overrides=staged.get("type_overrides"),
        )
        st.markdown(theme.fk_graph_svg(catalog_data=staged_cat), unsafe_allow_html=True)
        integrity = mapper.validate_integrity(
            fixture=staged["tables"],
            schema=None,
            dsn=dsn,
            pk_overrides=staged.get("pk_overrides"),
            approved_fks=current_fks,
        )
    else:
        active_cat = runtime.live_catalog(dsn=dsn, schema=active_schema)
        _page_header(
            "07",
            "Tablo İlişkileri",
            f"`{active_schema}` şeması için canlı Primary Key benzersizliği ve Foreign Key referans bütünlüğü doğrulaması.",
        )
        st.markdown(theme.fk_graph_svg(catalog_data=active_cat), unsafe_allow_html=True)

        mem_fixture: dict[str, Any] | None = None
        if st.session_state.get("files") and any("df" in f for f in st.session_state["files"]):
            mem_fixture = {
                str(f.get("table") or f.get("name")): f["df"]
                for f in st.session_state["files"]
                if "df" in f
            }
        elif not active_cat.get("is_live") and active_schema == "lab":
            mem_fixture = runtime.DEMO_FIXTURE

        integrity = mapper.validate_integrity(
            fixture=mem_fixture,
            schema=active_schema if active_cat.get("is_live") else None,
            dsn=dsn,
        )

    if integrity.get("all_valid"):
        st.success(f"`{integrity.get('schema', active_schema)}` şemasındaki tüm PK ve FK kısıtları doğrulandı ({integrity.get('source', 'canlı')}).")
    elif integrity.get("tables"):
        st.warning(f"`{integrity.get('schema', active_schema)}` şemasında bazı PK/FK kontrolleri uyarı verdi.")
    else:
        st.info(f"`{active_schema}` şemasında doğrulanacak tablo veya kısıt bulunamadı.")

    pk_rows = integrity.get("primary_keys", [])
    fk_rows = integrity.get("foreign_keys", [])
    c1, c2 = st.columns(2)
    with c1:
        st.subheader(f"Primary Key Benzersizliği ({len(pk_rows)})")
        if pk_rows:
            st.dataframe(
                pd.DataFrame([
                    {
                        "Tablo": p["table"],
                        "PK Sütunu": ", ".join(p["columns"]),
                        "Benzersiz / Toplam": p["ratio"],
                        "Durum": "✅ Geçerli" if p["valid"] else "❌ Tekrar Var",
                    }
                    for p in pk_rows
                ]),
                width="stretch",
                hide_index=True,
            )
        else:
            st.caption("Bu şemada tanımlı Primary Key bulunamadı.")
    with c2:
        st.subheader(f"Foreign Key Bütünlüğü ({len(fk_rows)})")
        if fk_rows:
            st.dataframe(
                pd.DataFrame([
                    {
                        "Kaynak": f"{f['from_table']}.{f['from_column']}",
                        "Hedef": f"{f['to_table']}.{f['to_column']}",
                        "Eşleşen / Toplam": f["ratio"],
                        "Durum": "✅ Geçerli" if f["valid"] else "❌ Yetim Kayıt",
                    }
                    for f in fk_rows
                ]),
                width="stretch",
                hide_index=True,
            )
        else:
            st.caption("Bu şemada tanımlı Foreign Key ilişkisi bulunmuyor.")

    with st.expander("Ham Bütünlük Raporu (JSON)", expanded=False):
        st.json(integrity)

    if has_staged and staged is not None:
        st.divider()
        st.subheader("İlişki Onayı ve Manuel FK Ekleme (`staged_import`)")
        det_fks = staged.get("detected_fks", [])
        has_approved_key = "approved_fks" in staged
        approved_list = staged.get("approved_fks") or []
        approved_set = {
            (fk["from_table"], fk["from_column"], fk["to_table"], fk["to_column"])
            for fk in approved_list
        }
        all_fks: list[dict[str, str]] = []
        seen_fk: set[tuple[str, str, str, str]] = set()
        for fk in list(det_fks) + list(approved_list):
            k = (fk["from_table"], fk["from_column"], fk["to_table"], fk["to_column"])
            if k not in seen_fk:
                seen_fk.add(k)
                all_fks.append(fk)

        edited_approved: list[dict[str, str]] = []
        if all_fks:
            fk_df = pd.DataFrame([
                {
                    "Onayla": (
                        (fk["from_table"], fk["from_column"], fk["to_table"], fk["to_column"]) in approved_set
                        if has_approved_key
                        else True
                    ),
                    "Kaynak": f"{fk['from_table']}.{fk['from_column']}",
                    "Hedef": f"{fk['to_table']}.{fk['to_column']}",
                }
                for fk in all_fks
            ])
            edited_fk_df = st.data_editor(
                fk_df,
                disabled=["Kaynak", "Hedef"],
                width="stretch",
                hide_index=True,
                key=f"rel_staged_fk_editor_{staged['schema']}",
            )
            for row, raw_fk in zip(edited_fk_df.to_dict("records"), all_fks):
                if row.get("Onayla"):
                    edited_approved.append(raw_fk)
        else:
            st.caption("Otomatik FK adayı bulunamadı; aşağıdan manuel FK ekleyebilirsiniz.")

        table_names = list(staged["tables"].keys())
        if len(table_names) >= 2:
            with st.expander("➕ Manuel FK İlişkisi Ekle (Tekil veya Çok Sütunlu)", expanded=False):
                mc1, mc2, mc3, mc4 = st.columns(4)
                from_tbl = mc1.selectbox("Kaynak Tablo", table_names, key="manual_fk_from_tbl")
                from_cols_sel = mc2.multiselect(
                    "Kaynak Sütun(lar)",
                    list(staged["tables"][from_tbl].columns),
                    key="manual_fk_from_cols",
                )
                to_tbl_opts = [t for t in table_names if t != from_tbl] or table_names
                to_tbl = mc3.selectbox("Hedef Tablo", to_tbl_opts, key="manual_fk_to_tbl")
                to_cols_sel = mc4.multiselect(
                    "Hedef Sütun(lar)",
                    list(staged["tables"][to_tbl].columns),
                    key="manual_fk_to_cols",
                )
                if st.button("FK Ekle", key="add_manual_fk_btn"):
                    if not from_cols_sel or not to_cols_sel:
                        st.warning("En az bir kaynak ve bir hedef sütun seçin.")
                    elif len(from_cols_sel) != len(to_cols_sel):
                        st.warning("Bileşik FK için seçilen kaynak ve hedef sütun sayıları eşit olmalıdır.")
                    else:
                        new_fk: dict[str, Any] = {
                            "from_table": from_tbl,
                            "from_column": ", ".join(from_cols_sel),
                            "to_table": to_tbl,
                            "to_column": ", ".join(to_cols_sel),
                        }
                        if len(from_cols_sel) > 1:
                            new_fk["from_columns"] = list(from_cols_sel)
                            new_fk["to_columns"] = list(to_cols_sel)
                        new_key = (from_tbl, new_fk["from_column"], to_tbl, new_fk["to_column"])
                        base_list = list(edited_approved)
                        if all((f["from_table"], f["from_column"], f["to_table"], f["to_column"]) != new_key for f in base_list):
                            base_list.append(new_fk)
                        staged["approved_fks"] = base_list
                        st.rerun()

        rb1, rb2 = st.columns(2)
        with rb1:
            if st.button("💾 Onaylı FK'ları Kaydet", key="save_rel_fks_btn"):
                staged["approved_fks"] = edited_approved
                st.success(f"{len(edited_approved)} FK ilişkisi kaydedildi.")
                st.rerun()
        with rb2:
            if st.button("📥 Veri Aktarımına Dön (PostgreSQL'e Yükle)", type="primary", key="rel_back_import_btn"):
                staged["approved_fks"] = edited_approved
                st.session_state.related = True
                _go("02 · Veri Kaynakları")
    else:
        if st.button("İlişkileri Onayla ve PostgreSQL'e Geç →", type="primary"):
            st.session_state.related = True
            _go("08 · PostgreSQL Veri Merkezi")


def postgres_hub() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    dsn = _active_dsn()
    _page_header("08", "PostgreSQL Veri Merkezi", f"Aktif şema (`{active_schema}`) canlı tablo ve kayıt gezgini.")

    with st.expander("🔌 Dış PostgreSQL Bağlantısı (DSN)", expanded=bool(dsn)):
        st.caption("Kendi PostgreSQL veritabanınıza bağlanmak için DSN girin. Boş bırakılırsa yerel Docker PG kullanılır.")
        dsn_val = st.text_input(
            "PostgreSQL Bağlantı Adresi (DSN)",
            value=dsn or "",
            placeholder="postgresql://kullanici:sifre@host:5432/veritabani",
            key="hub_dsn_input",
        )
        dc1, dc2 = st.columns(2)
        if dc1.button("Dış Veritabanına Bağlan", type="primary", key="hub_connect_dsn"):
            st.session_state.active_dsn = dsn_val.strip()
            schemas = loader.list_user_schemas(dsn=st.session_state.active_dsn or None)
            if schemas and st.session_state.get("active_schema") not in schemas:
                st.session_state.pending_schema = schemas[0]
            st.rerun()
        if dc2.button("Yerel Docker PG'ye Dön", key="hub_reset_dsn"):
            st.session_state.active_dsn = ""
            st.session_state.pending_schema = "lab"
            st.rerun()

    services = runtime.check_services(dsn=dsn)
    cat = runtime.live_catalog(dsn=dsn, schema=active_schema)
    table_names = list(cat.get("tables", {}).keys()) or ([] if dsn else ["customers", "products", "orders", "order_items"])

    c1, c2, c3 = st.columns(3)
    c1.metric("Aktif Şema", active_schema)
    c2.metric("PostgreSQL Durumu", ("Bağlı (Dış PG)" if dsn else "Bağlı") if services["postgres"] else "DEMO (Kapalı)")
    c3.metric("Tablo Sayısı", len(table_names))

    if active_schema == "lab" and services["postgres"] and not dsn:
        if st.button("🔄 Demo Verisini (512 Sipariş) PostgreSQL `lab` Şemasına Eşitle", type="primary"):
            counts = loader.sync_demo_fixture_to_postgres(dsn=dsn)
            st.session_state.imported = True
            st.success(f"PostgreSQL `lab` şeması eşitlendi: {counts}")

    if not table_names:
        st.warning(f"`{active_schema}` şemasında görüntülenecek tablo bulunamadı.")
        return

    tab_name = st.selectbox("Tablo Seçin", table_names)
    if services["postgres"] and cat.get("is_live"):
        res = runtime.execute(
            f"SELECT * FROM {active_schema}.{tab_name} LIMIT 30;",
            dsn=dsn,
            allow_demo=False,
            catalog_data=cat,
        )
        if res.get("rows"):
            st.dataframe(pd.DataFrame(res["rows"], columns=res["columns"]), width="stretch", hide_index=True)
        else:
            st.info(f"`{active_schema}.{tab_name}` tablosunda kayıt yok.")
    elif not dsn and tab_name in runtime.DEMO_FIXTURE:
        rows = runtime.DEMO_FIXTURE[tab_name]
        st.dataframe(pd.DataFrame(rows[:20]), width="stretch", hide_index=True)
    else:
        st.warning("Canlı PostgreSQL bağlantısı kapalı.")

    st.divider()
    with st.expander("🗂️ Veri Seti Yöneticisi (F02) ve Veri Setleri Arası İlişkiler", expanded=False):
        ds_items = datasets.list_datasets(dsn=dsn)
        st.dataframe(
            pd.DataFrame([
                {
                    "Şema": d["schema"],
                    "Görünen Ad": d["display_name"],
                    "Açıklama": d["description"],
                    "Profil": "Hazır" if d["profile_ready"] else "Yok",
                    "MeMo": "Hazır" if d["memo_ready"] else "RAG Yolu",
                }
                for d in ds_items
            ]),
            width="stretch",
            hide_index=True,
        )

        m_c1, m_c2 = st.columns(2)
        with m_c1:
            with st.form("ds_meta_form"):
                st.markdown(f"**`{active_schema}` Üst Bilgisini Güncelle**")
                cur_meta = next((d for d in ds_items if d["schema"] == active_schema), {})
                new_dname = st.text_input("Görünen Ad", value=cur_meta.get("display_name", active_schema))
                new_ddesc = st.text_input("Açıklama", value=cur_meta.get("description", ""))
                if st.form_submit_button("Bilgileri Kaydet"):
                    datasets.register_dataset(active_schema, display_name=new_dname, description=new_ddesc)
                    st.success("Veri seti bilgileri kaydedildi.")
                    st.rerun()
        with m_c2:
            st.markdown("**Veri Seti İşlemleri**")
            if st.button("🔄 Şemayı Yeniden Keşfet", key="rediscover_schema_btn", width="stretch"):
                fresh = runtime.live_catalog(dsn=dsn, schema=active_schema)
                if active_schema != "lab":
                    profiles.ensure_profile_from_catalog(active_schema, fresh)
                st.success(f"`{active_schema}` yeniden keşfedildi: {len(fresh.get('tables', {}))} tablo.")
            if active_schema != "lab":
                drop_pg = st.checkbox("PostgreSQL şemasını da kalıcı sil (DROP SCHEMA)", value=False, key="drop_pg_chk")
                if st.button(f"🗑️ `{active_schema}` Veri Setini Sil", key="del_ds_btn", width="stretch"):
                    d_res = datasets.delete_dataset(active_schema, drop_pg_schema=drop_pg, dsn=dsn)
                    if d_res.get("deleted"):
                        st.session_state.pending_schema = "lab"
                        st.success(f"`{active_schema}` silindi.")
                        st.rerun()

        st.markdown("**Veri Setleri Arası Açık İlişkiler**")
        xrefs = datasets.list_cross_dataset_relations()
        if xrefs:
            for xr in xrefs:
                xc1, xc2 = st.columns([5, 1])
                xc1.markdown(
                    f"`{xr['id']}` · `{xr['from_schema']}.{xr['from_table']}.{xr['from_column']}` → "
                    f"`{xr['to_schema']}.{xr['to_table']}.{xr['to_column']}`"
                    + (f" ({xr['note']})" if xr.get("note") else "")
                )
                if xc2.button("Sil", key=f"del_xr_{xr['id']}"):
                    datasets.delete_cross_dataset_relation(xr["id"])
                    st.rerun()
        else:
            st.caption("Henüz veri setleri arası tanımlı ilişki yok.")

        with st.form("add_xref_form"):
            schemas_avail = [d["schema"] for d in ds_items] or [active_schema]
            x1, x2, x3 = st.columns(3)
            f_sc = x1.selectbox("Kaynak Şema", schemas_avail, key="xr_f_sc")
            f_tb = x2.text_input("Kaynak Tablo", placeholder="employees")
            f_cl = x3.text_input("Kaynak Sütun", placeholder="city")
            y1, y2, y3 = st.columns(3)
            t_sc = y1.selectbox("Hedef Şema", schemas_avail, key="xr_t_sc")
            t_tb = y2.text_input("Hedef Tablo", placeholder="customers")
            t_cl = y3.text_input("Hedef Sütun", placeholder="city")
            x_note = st.text_input("Açıklama (Opsiyonel)", placeholder="Şehir bazlı çapraz analiz ilişkisi")
            if st.form_submit_button("İlişkiyi Tanımla") and f_tb.strip() and f_cl.strip() and t_tb.strip() and t_cl.strip():
                datasets.add_cross_dataset_relation(f_sc, f_tb, f_cl, t_sc, t_tb, t_cl, note=x_note)
                st.success("Veri setleri arası ilişki kaydedildi.")
                st.rerun()


def knowledge_factory_page() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    _page_header("09", "Knowledge Dataset Factory (L2)", f"Aktif Şema: `{active_schema}` · Bilgi veri setleri ve izole şema profili.")

    if active_schema != "lab":
        cat = runtime.live_catalog(dsn=_active_dsn(), schema=active_schema)
        prof = profiles.ensure_profile_from_catalog(active_schema, cat)
        st.info(
            f"`{active_schema}` şeması satış veri tabanından izole kendi bilgi profilini "
            f"(`data/profiles/{active_schema}.json`) kullanır. Tüm ekleme, düzenleme ve silme işlemleri burada kalıcı olarak saklanır."
        )

        dyn_syns = knowledge.dynamic_synonyms_for_catalog(cat, extra_synonyms=prof.get("synonyms"))
        user_syns = prof.get("synonyms", [])
        rules_list = prof.get("business_rules", [])
        shots_list = prof.get("few_shots", [])
        kpis_list = prof.get("kpis", [])

        p_tab1, p_tab2, p_tab3, p_tab4, p_tab5 = st.tabs([
            "Şema Sözlüğü (Düzenle)",
            f"RAG-01 Kavramlar ({len(user_syns)} özel · {len(dyn_syns)} toplam)",
            f"İş Kuralları ({len(rules_list)})",
            f"RAG-04 Few-Shot ({len(shots_list)})",
            f"📐 Semantik KPI'lar ({len(kpis_list)})",
        ])

        with p_tab1:
            t_rows = [
                {"Tablo": t, "Açıklama": desc}
                for t, desc in prof.get("table_descriptions", {}).items()
            ]
            if t_rows:
                st.markdown("**Tablo Açıklamaları**")
                ed_t_df = st.data_editor(
                    pd.DataFrame(t_rows),
                    disabled=["Tablo"],
                    width="stretch",
                    hide_index=True,
                    key=f"kf_tdesc_editor_{active_schema}",
                )
                if st.button("💾 Tablo Açıklamalarını Kaydet", key=f"kf_save_tdesc_{active_schema}"):
                    upd_t = profiles.update_table_descriptions(active_schema, ed_t_df.to_dict("records"))
                    st.success(f"{upd_t['updated']} tablo açıklaması güncellendi.")
                    st.rerun()

            st.markdown("**Sütun Açıklamaları**")
            rows = [
                {"Tablo": t, "Sütun": c, "Açıklama": desc}
                for t, cols in prof.get("column_descriptions", {}).items()
                for c, desc in cols.items()
            ]
            if rows:
                edited_df = st.data_editor(
                    pd.DataFrame(rows),
                    disabled=["Tablo", "Sütun"],
                    width="stretch",
                    hide_index=True,
                    key=f"kf_desc_editor_{active_schema}",
                )
                d_c1, d_c2 = st.columns(2)
                if d_c1.button("💾 Sütun Açıklamalarını Kaydet", type="primary", key=f"kf_save_desc_{active_schema}", width="stretch"):
                    upd = profiles.update_column_descriptions(active_schema, edited_df.to_dict("records"))
                    st.success(f"{upd['updated']} sütun açıklaması güncellendi.")
                    st.rerun()
                if d_c2.button("🔄 Otomatik Açıklamalara Sıfırla", key=f"kf_reset_desc_{active_schema}", width="stretch"):
                    profiles.reset_schema_descriptions(active_schema, cat)
                    st.success("Şema açıklamaları katalogdan otomatik olarak sıfırlandı.")
                    st.rerun()
            else:
                st.info("Bu şemada düzenlenecek sütun bulunamadı.")

        with p_tab2:
            avail_targets = [f"{t}.{c}" for t, ti in cat.get("tables", {}).items() for c in ti.get("columns", {}).keys()]
            if avail_targets:
                st.caption("Örnek hedefler: " + ", ".join(f"`{t}`" for t in avail_targets[:8]))
            with st.form(f"add_custom_synonym_form_{active_schema}"):
                st.subheader(f"🔗 `{active_schema}` İçin RAG-01 Kavram Eşlemesi Ekle")
                sc1, sc2 = st.columns(2)
                s_phrase = sc1.text_input("Türkçe Kavram", placeholder="Örn: brüt ücret")
                s_target = sc2.text_input("Hedef Tablo / Sütun", placeholder="Örn: employees.salary")
                if st.form_submit_button("Kavramı Profile Kaydet", type="primary") and s_phrase.strip() and s_target.strip():
                    s_res = profiles.add_profile_synonym(active_schema, s_phrase, s_target)
                    if s_res.get("saved"):
                        st.success(f"Kavram kaydedildi: `{s_phrase}` → `{s_target}`")
                        st.rerun()
                    else:
                        st.warning(s_res.get("reason", "Kaydedilemedi."))

            st.subheader(f"Özel Kavram Eşlemeleri ({len(user_syns)})")
            if not user_syns:
                st.caption("Henüz elle eklenmiş kavram yok; yukarıdaki formdan ekleyebilirsiniz.")
            else:
                for idx, syn in enumerate(user_syns):
                    r1, r2, r3 = st.columns([3, 3, 1])
                    r1.markdown(f"**{syn.get('phrase', '')}**")
                    r2.code(syn.get("target", ""), language="text")
                    if r3.button("🗑️ Sil", key=f"del_syn_{active_schema}_{idx}", width="stretch"):
                        profiles.delete_profile_synonym(active_schema, syn.get("phrase", ""), syn.get("target", ""))
                        st.rerun()

            with st.expander(f"Otomatik + Özel Tüm RAG-01 Kavramları ({len(dyn_syns)})", expanded=False):
                st.dataframe(pd.DataFrame(dyn_syns), width="stretch", hide_index=True)

        with p_tab3:
            with st.form(f"add_custom_rule_form_{active_schema}"):
                st.subheader(f"➕ `{active_schema}` İçin Yeni İş Kuralı Ekle")
                r_title = st.text_input("Kural Başlığı", placeholder="Örn: Yalnızca Aktif Çalışanlar")
                r_text = st.text_area("Kural Açıklaması", placeholder="Örn: Maaş ortalamalarında is_active = True olan çalışanlar dahil edilir.")
                r_must = st.text_input("Denetçi Anahtar İfadesi (Opsiyonel)", placeholder="Örn: is_active")
                if st.form_submit_button("Kuralı Profile Kaydet", type="primary") and r_text.strip():
                    added = profiles.add_profile_rule(active_schema, r_title, r_text, must_contain=r_must)
                    st.success(f"Kural kaydedildi: {added['id']} — {added['title']}")
                    st.rerun()

            st.subheader(f"Kayıtlı İş Kuralları ({len(rules_list)})")
            if not rules_list:
                st.caption("Bu şema için kayıtlı özel iş kuralı yok.")
            else:
                for r in rules_list:
                    rid = r.get("id", "")
                    with st.expander(f"{rid} · {r.get('title', '')}", expanded=False):
                        ed_title = st.text_input("Başlık", value=r.get("title", ""), key=f"rule_title_{active_schema}_{rid}")
                        ed_text = st.text_area("Kural Açıklaması", value=r.get("rule", ""), key=f"rule_text_{active_schema}_{rid}")
                        ed_must = st.text_input("Denetçi İfadesi (must_contain)", value=r.get("must_contain", ""), key=f"rule_must_{active_schema}_{rid}")
                        rb1, rb2 = st.columns(2)
                        if rb1.button("💾 Güncelle", key=f"upd_rule_{active_schema}_{rid}", width="stretch"):
                            profiles.update_profile_rule(active_schema, rid, ed_title, ed_text, must_contain=ed_must)
                            st.success(f"{rid} güncellendi.")
                            st.rerun()
                        if rb2.button("🗑️ Sil", key=f"del_rule_{active_schema}_{rid}", width="stretch"):
                            profiles.delete_profile_rule(active_schema, rid)
                            st.rerun()

        with p_tab4:
            if st.button("🔄 Otomatik Few-Shot'ları (AFS) Yenile", key=f"refresh_afs_{active_schema}"):
                ref_res = profiles.refresh_auto_few_shots(active_schema, cat)
                st.success(f"{ref_res['auto_count']} otomatik örnek yenilendi (kullanıcı örnekleri korundu: {ref_res['user_count']}).")
                st.rerun()

            with st.form(f"add_custom_fs_form_{active_schema}"):
                st.subheader(f"➕ `{active_schema}` İçin Manuel Few-Shot SQL Ekle")
                fs_q = st.text_input("Türkçe Soru", placeholder="Örn: Aktif çalışan sayısını göster.")
                fs_sql = st.text_area("PostgreSQL SELECT Sorgusu", placeholder=f"SELECT COUNT(*) FROM {active_schema}.<tablo>;")
                if st.form_submit_button("Few-Shot Ekle", type="primary") and fs_q.strip() and fs_sql.strip():
                    val = runtime.validate(fs_sql, catalog_data=cat)
                    if not val["valid"]:
                        st.error(f"SQL doğrulama hatası: {val['error']}")
                    else:
                        fs_res = profiles.add_profile_few_shot(
                            active_schema,
                            fs_q,
                            fs_sql,
                            tables=val.get("tables", []),
                        )
                        if fs_res.get("saved"):
                            st.success(f"Few-Shot kaydedildi: {fs_res['record']['id']}")
                            st.rerun()
                        else:
                            st.warning(fs_res.get("reason", "Kaydedilemedi."))

            st.subheader(f"Kayıtlı Few-Shot Örnekleri ({len(shots_list)})")
            if not shots_list:
                st.caption("Kayıtlı few-shot yok. Yukarıdan ekleyebilir veya 'Otomatik Few-Shot'ları Yenile' düğmesini kullanabilirsiniz.")
            else:
                for fs in shots_list:
                    fs_id = fs.get("id", "")
                    origin = "Otomatik Şema Few-Shot" if fs.get("auto_generated") else "Kullanıcı Onaylı"
                    with st.container(border=True):
                        fc1, fc2 = st.columns([5, 1])
                        fc1.markdown(f"**`{fs_id}`** · *{origin}* — {fs.get('question', '')}")
                        if fc2.button("🗑️ Sil", key=f"del_fs_{active_schema}_{fs_id}", width="stretch"):
                            profiles.delete_profile_few_shot(active_schema, fs_id)
                            st.rerun()
                        st.code(fs.get("sql", ""), language="sql")

        with p_tab5:
            avail_tables = list(cat.get("tables", {}).keys())
            avail_cols = [f"{t}.{c}" for t, ti in cat.get("tables", {}).items() for c in ti.get("columns", {}).keys()]
            with st.form(f"add_kpi_form_{active_schema}"):
                st.subheader(f"📐 `{active_schema}` İçin Semantik KPI Tanımla")
                kc1, kc2 = st.columns(2)
                k_name = kc1.text_input("KPI Adı", placeholder="Örn: Ortalama Maaş")
                k_unit = kc2.text_input("Ölçü Birimi", placeholder="Örn: TL")
                k_syns = st.text_input("Türkçe Eş Anlamlı İfadeler (virgülle)", placeholder="ortalama ucret, maas ortalamasi")
                k_desc = st.text_input("Türkçe Açıklama", placeholder="Aktif çalışanların aylık ortalama maaşı")
                k_formula = st.text_input("SQL Hesaplama İfadesi", placeholder="ROUND(AVG(salary::numeric), 2)")
                kt1, kt2 = st.columns(2)
                k_tables = kt1.multiselect("İlgili Tablolar", avail_tables, default=avail_tables[:1])
                k_cols = kt2.multiselect("İlgili Sütunlar", avail_cols)
                k_flt = st.text_input("Zorunlu Filtreler (Opsiyonel)", placeholder="Örn: is_active = TRUE")
                k_app = st.checkbox("Onaylı KPI (RAG ve SQL üretiminde kullanılsın)", value=True)
                if st.form_submit_button("KPI Tanımını Kaydet", type="primary"):
                    k_res = profiles.add_profile_kpi(
                        active_schema,
                        name=k_name,
                        synonyms=k_syns,
                        description=k_desc,
                        formula=k_formula,
                        tables=k_tables,
                        columns=k_cols,
                        mandatory_filters=k_flt,
                        unit=k_unit,
                        approved=k_app,
                        catalog_data=cat,
                    )
                    if k_res.get("saved"):
                        st.success(f"KPI kaydedildi: {k_res['record']['id']} — {k_res['record']['name']}")
                        st.rerun()
                    else:
                        st.error(k_res.get("reason", "KPI kaydedilemedi."))

            st.subheader(f"Tanımlı Semantik KPI'lar ({len(kpis_list)})")
            if not kpis_list:
                st.caption("Henüz tanımlı KPI yok. Yukarıdaki formdan ekleyebilirsiniz.")
            else:
                for kpi in kpis_list:
                    kid = kpi.get("id", "")
                    badge = "✅ Onaylı" if kpi.get("approved") else "⏳ Onay Bekliyor"
                    with st.expander(f"{kid} · {kpi.get('name', '')} [{badge}]", expanded=False):
                        ek_name = st.text_input("KPI Adı", value=kpi.get("name", ""), key=f"ek_name_{active_schema}_{kid}")
                        ek_syns = st.text_input("Eş Anlamlılar", value=", ".join(kpi.get("synonyms", [])), key=f"ek_syns_{active_schema}_{kid}")
                        ek_desc = st.text_input("Açıklama", value=kpi.get("description", ""), key=f"ek_desc_{active_schema}_{kid}")
                        ek_form = st.text_input("SQL İfadesi", value=kpi.get("formula", ""), key=f"ek_form_{active_schema}_{kid}")
                        ek_flt = st.text_input("Zorunlu Filtre", value=kpi.get("mandatory_filters", ""), key=f"ek_flt_{active_schema}_{kid}")
                        ek_unit = st.text_input("Birim", value=kpi.get("unit", ""), key=f"ek_unit_{active_schema}_{kid}")
                        ek_app = st.checkbox("Onaylı", value=bool(kpi.get("approved")), key=f"ek_app_{active_schema}_{kid}")
                        kb1, kb2 = st.columns(2)
                        if kb1.button("💾 KPI Güncelle", key=f"upd_kpi_{active_schema}_{kid}", width="stretch"):
                            ures = profiles.update_profile_kpi(
                                active_schema, kid, ek_name, ek_syns, ek_desc, ek_form,
                                kpi.get("tables", []), kpi.get("columns", []),
                                mandatory_filters=ek_flt, unit=ek_unit, approved=ek_app,
                            )
                            if ures.get("updated"):
                                st.success(f"{kid} güncellendi.")
                                st.rerun()
                            else:
                                st.error(ures.get("reason", "Güncellenemedi."))
                        if kb2.button("🗑️ Sil", key=f"del_kpi_{active_schema}_{kid}", width="stretch"):
                            profiles.delete_profile_kpi(active_schema, kid)
                            st.rerun()

        with st.expander("🔍 Canlı RAG-01/02/04 Doğrulama (Yeniden Başlatma Gerektirmez)", expanded=False):
            st.caption(
                "Bu profilde yaptığınız tüm sözlük, kavram, iş kuralı ve few-shot değişiklikleri "
                "yeniden başlatmaya gerek kalmadan RAG motoru tarafından anında kullanılır."
            )
            test_q = st.text_input(
                "Test Sorusu",
                placeholder="Örn: Eklediğiniz kavram veya iş kuralını tetikleyen bir Türkçe soru yazın",
                key=f"kf_live_rag_q_{active_schema}",
            )
            if st.button("RAG'da Anında Test Et", key=f"kf_live_rag_btn_{active_schema}") and test_q.strip():
                rag_res = rag.retrieve(test_q.strip(), live_schema=cat)
                rc1, rc2 = st.columns(2)
                with rc1:
                    st.markdown("**RAG-01 Eşleşen Kavramlar**")
                    st.json(rag_res.get("schema_links", []))
                    st.markdown("**Seçilen İş Kuralları**")
                    st.json(rag_res.get("business_rules", []))
                with rc2:
                    st.markdown("**RAG-02 En İlgili Sütunlar**")
                    st.json([
                        {"table": c.get("table"), "column": c.get("column"), "desc": c.get("description")}
                        for c in rag_res.get("relevant_columns", [])[:5]
                    ])
                    st.markdown("**RAG-04 Seçilen Few-Shot Örnekleri**")
                    st.json(rag_res.get("few_shot_examples", []))
        return

    st.info(
        "`lab` şeması 40 Gold SQL ve 100 senaryo benchmark verisini korumak için salt okunurdur. "
        "Tam Ekle / Düzenle / Sil / Yenile yönetimi için sol menüden `hr_demo` veya kendi yüklediğiniz bir şemayı seçin."
    )
    inv = knowledge_factory.dataset_inventory()
    st.dataframe(pd.DataFrame(inv), width="stretch", hide_index=True)

    tab1, tab2, tab3 = st.tabs(["30 İş Kuralı", "200 Türkçe Kavram", "60 Few-Shot SQL"])
    with tab1:
        cat = knowledge.load_json("catalog.json")
        st.dataframe(pd.DataFrame(cat["business_rules"]), width="stretch", hide_index=True)
    with tab2:
        st.dataframe(pd.DataFrame(knowledge.synonyms()), width="stretch", hide_index=True)
    with tab3:
        st.dataframe(pd.DataFrame(knowledge.few_shots()), width="stretch", hide_index=True)


def rag_center() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    active_cat = runtime.live_catalog(dsn=_active_dsn(), schema=active_schema)
    sample_qs = rag.sample_questions_for_catalog(active_cat)
    if st.session_state.get("rag_question_schema") != active_schema:
        st.session_state.rag_question_schema = active_schema
        st.session_state.rag_question = sample_qs[0]
    _page_header("10", "RAG Bilgi Merkezi (L3)", f"Aktif şema (`{active_schema}`) için 4 dinamik RAG bileşeni: Schema Linking, Hybrid Retrieval, FK Graph, Few-Shot.")
    q = st.text_input("Örnek Türkçe Soru", value=st.session_state.rag_question)
    st.session_state.rag_question = q
    q_cols = st.columns(min(3, len(sample_qs)))
    for i, sq in enumerate(sample_qs[:3]):
        if q_cols[i].button(f"Örnek {i+1}: {sq[:38]}...", key=f"rag_center_sample_{i}"):
            st.session_state.rag_question = sq
            st.rerun()

    val_matches = runtime.search_cell_values(q, active_cat, dsn=_active_dsn())
    ctx = rag.retrieve(q, live_schema=active_cat, mode="E1", value_matches=val_matches)
    st.info(f"Şema: `{active_schema}` | RAG vektör motoru: `{ctx.get('rag_backend')}` | Seçilen tablolar: {', '.join(ctx['selected_tables'])}")

    t1, t2, t3, t4, t5 = st.tabs([
        "RAG-01 Schema Linking",
        "RAG-02 Hybrid Retrieval",
        "RAG-03 FK Graph",
        "RAG-04 Few-Shot",
        f"Hücre Değerleri ({len(val_matches)})",
    ])
    with t1:
        st.dataframe(pd.DataFrame(ctx["schema_links"]), width="stretch", hide_index=True)
    with t2:
        st.dataframe(pd.DataFrame(ctx["relevant_columns"]), width="stretch", hide_index=True)
    with t3:
        st.markdown(theme.fk_graph_svg(ctx["selected_tables"], catalog_data=active_cat), unsafe_allow_html=True)
        fk_list = active_cat.get("foreign_keys", [])
        if fk_list:
            fk_rows = [
                {
                    "Kaynak": f"{fk['from_table']}.{fk['from_column']}",
                    "Hedef": f"{fk['to_table']}.{fk['to_column']}",
                    "Kaynak Türü": "Otomatik Sütun Çıkarımı (Inferred FK)" if fk.get("inferred") else "PostgreSQL Constraint",
                }
                for fk in fk_list
            ]
            st.dataframe(pd.DataFrame(fk_rows), width="stretch", hide_index=True)
        st.write("JOIN Planı:", ctx["join_plan"])
        if ctx["join_ambiguities"]:
            st.warning(f"JOIN Belirsizliği: {ctx['join_ambiguities']}")
    with t4:
        for ex in ctx["few_shot_examples"]:
            origin = "Otomatik Şema Few-Shot" if ex.get("auto_generated") else "Kullanıcı Onaylı / Havuz"
            with st.expander(f"{ex['id']} · [{origin}] · {ex['question']}"):
                st.code(ex["sql"], language="sql")
    with t5:
        if val_matches:
            st.dataframe(pd.DataFrame(val_matches), width="stretch", hide_index=True)
        else:
            st.caption("Soru içinde veritabanı metin hücreleriyle doğrudan eşleşen özel değer bulunmadı (salt okunur ve yetki kontrollü arama).")


def memo_and_cb2() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    active_cat = runtime.live_catalog(dsn=_active_dsn(), schema=active_schema)
    _page_header("11", "MeMo (L4) ve Context Builder 2.0 (L5)", f"Aktif Şema: `{active_schema}` · Dinamik bellek yönetimi ve 5 modüllü Context Builder 2.0.")
    status = management.memory_status(schema_name=active_schema)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Temel Model (HF)", "Hazır" if status["base_model_ready"] else "Yok")
    c2.metric("MeMo Adapter", "Hazır" if status["adapter_ready"] else "Yok (İsteğe Bağlı)")
    c3.metric("Aktif Çalışma Yolu", status.get("fallback_mode", "RAG + Aktif LLM"))
    c4.metric("QA Doğruluk", f"{status['qa_accuracy'] * 100:.1f}%" if status["qa_accuracy"] is not None else "—")

    with st.expander("📘 MeMo Eğitimi İçin Neler Gereklidir? (İsteğe Bağlı Katman)", expanded=not status["adapter_ready"]):
        st.markdown(
            "MeMo kurumsal bellek eğitimi **zorunlu değildir**. Eğitilmiş bir adapter bulunmadığında sistem otomatik olarak "
            "**RAG (Schema Linking + E5 + FK Graph + Few-Shot) + Seçili LLM** yolunu kullanır.\n\n"
            f"`{active_schema}` şeması için MeMo LoRA eğitimi yapmak isterseniz gerekenler:"
        )
        st.dataframe(pd.DataFrame(status.get("requirements_checklist", [])), width="stretch", hide_index=True)

    b1, b2 = st.columns(2)
    with b1:
        if st.button("Reflection QA (300/60/100) Üret"):
            res = management.run_memory("reflection")
            st.success("Reflection QA dosyaları outputs/ altına yazıldı.") if res["ok"] else st.error(res["stderr"])
    with b2:
        device = st.selectbox("Eğitim Cihazı", ["cpu", "cuda"])
        if st.button("MeMo LoRA Eğitimi Başlat"):
            res = management.run_memory("train", device=device, epochs=3)
            st.success("Eğitim tamamlandı.") if res["ok"] else st.warning(res["stderr"] or res["stdout"])

    st.subheader(f"Context Builder 2.0 (5 Modül: builder, formatter, budget, validator, trace) · `{active_schema}`")
    ctx = rag.retrieve(st.session_state.rag_question, live_schema=active_cat, mode="E1")
    st.write("Token Bütçesi:", ctx["token_report"])
    st.dataframe(pd.DataFrame(ctx["cb_trace"]), width="stretch", hide_index=True)


MODE_LABELS = {
    "E0": "E0 · Yalnız Qwen",
    "E1": "E1 · Qwen + RAG",
    "E2": "E2 · Qwen + RAG + MeMo",
}


def _memo_used(ctx: dict[str, Any] | None) -> bool:
    return bool(ctx) and any(str(r).startswith("[MeMo") for r in ctx.get("business_rules", []))


def _run_comparison(
    question: str,
    catalog_data: dict[str, Any] | None = None,
    model: str | None = None,
) -> dict[str, dict[str, Any]]:
    """Aynı soruyu E0, E1 ve E2 modlarında üretir (hiçbirini çalıştırmaz)."""
    import time

    services = runtime.check_services(dsn=_active_dsn())
    gate = runtime.inspect_question(
        question,
        catalog_data=catalog_data,
        use_llm_fallback=bool(services["ollama"]),
        model=model,
        ollama_url=runtime.DEFAULT_OLLAMA_URL,
    )
    if gate["status"] != "OK":
        return {m: {**gate, "elapsed": 0.0} for m in MODE_LABELS}

    results: dict[str, dict[str, Any]] = {}
    progress = st.progress(0.0, text="Karşılaştırma başlıyor...")
    for i, mode in enumerate(MODE_LABELS):
        progress.progress(i / 3, text=f"{MODE_LABELS[mode]} için SQL üretiliyor...")
        start = time.perf_counter()
        if services["ollama"]:
            res = runtime.generate_checked(
                question,
                mode=mode,
                catalog_data=catalog_data,
                model=model,
                auto_repair=False,
                gate_result=gate,
            )
        else:
            # Model kapalıyken sahte SQL üretilmez; yalnızca bağlam farkı gösterilir.
            res = {
                "status": "MODEL_UNAVAILABLE",
                "reason": "Ollama kapalı; yalnızca RAG bağlamı karşılaştırılıyor.",
                "context": rag.retrieve(question, live_schema=catalog_data, mode=mode),
            }
        res["elapsed"] = round(time.perf_counter() - start, 2)
        results[mode] = res
    progress.progress(1.0, text="Karşılaştırma tamamlandı.")
    return results


def _run_model_ab(
    question: str,
    mode: str,
    model_a: str,
    model_b: str,
    catalog_data: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Aynı soru ve bağlam üzerinde iki farklı Ollama modelini yan yana kıyaslar."""
    import time

    services = runtime.check_services(dsn=_active_dsn())
    gate = runtime.inspect_question(
        question,
        catalog_data=catalog_data,
        use_llm_fallback=bool(services["ollama"]),
        model=model_a,
        ollama_url=runtime.DEFAULT_OLLAMA_URL,
    )
    if gate["status"] != "OK":
        return {model_a: {**gate, "elapsed": 0.0}, model_b: {**gate, "elapsed": 0.0}}

    out: dict[str, dict[str, Any]] = {}
    for m_name in (model_a, model_b):
        start = time.perf_counter()
        if services["ollama"]:
            res = runtime.generate_checked(
                question,
                mode=mode,
                catalog_data=catalog_data,
                model=m_name,
                auto_repair=False,
                gate_result=gate,
            )
        else:
            res = {
                "status": "MODEL_UNAVAILABLE",
                "reason": f"{m_name} için Ollama sunucusu kapalı.",
            }
        res["elapsed"] = round(time.perf_counter() - start, 2)
        out[m_name] = res
    return out


def _render_context_panel(ctx: dict[str, Any], key_prefix: str, catalog_data: dict[str, Any] | None = None) -> None:
    """Qwen'e giden tam prompt'u ve CB01–CB12 bağlam bileşenlerini gösterir."""
    tok = ctx.get("token_report", {})
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Mod", ctx.get("mode", "—"))
    m2.metric("Tablo", len(ctx.get("schema", {})))
    m3.metric("İş Kuralı", len(ctx.get("business_rules", [])))
    m4.metric("Token", f"{tok.get('estimated_input_tokens', '—')} / {tok.get('input_budget_tokens', '—')}")

    if ctx.get("mode") == "E2":
        if _memo_used(ctx):
            st.success("MeMo kurumsal bellek yanıtı bağlama eklendi.")
        else:
            st.warning("MeMo adapter eğitilmediği için E2, RAG iş kurallarına geri düştü (E1 ile aynı bağlam).")
    if ctx.get("conflicts"):
        st.warning(f"CB07 çelişki/uyarı: {ctx['conflicts']}")

    tabs = st.tabs(["Prompt", "Tablolar & JOIN", "🕸️ Bilgi Grafı", "İş Kuralları", "Few-Shot", "Kavram Eşleme", "CB01–CB12 İzi"])
    with tabs[0]:
        st.caption("Sistem mesajı")
        st.code(ctx.get("system_prompt", ""), language="text")
        st.caption("Kullanıcı mesajı (Qwen3.5-4B'ye giden tam metin)")
        st.code(ctx.get("prompt", ""), language="text")
    with tabs[1]:
        st.write("**Seçilen tablolar:**", ", ".join(ctx.get("selected_tables", [])) or "—")
        st.write("**Başlangıç (seed) tabloları:**", ", ".join(ctx.get("seed_tables", [])) or "—")
        st.markdown(theme.fk_graph_svg(ctx.get("selected_tables", []), catalog_data=catalog_data), unsafe_allow_html=True)
        st.write("**JOIN planı:**")
        if ctx.get("join_plan"):
            for j in ctx["join_plan"]:
                st.code(j, language="sql")
        else:
            st.caption("JOIN planı yok (E0 modu veya tek tablo).")
        cols = ctx.get("relevant_columns", [])
        if cols:
            st.write("**Hybrid Retrieval sütun skorları:**")
            st.dataframe(
                pd.DataFrame(cols)[[c for c in ["table", "column", "bm25", "vector", "rrf"] if c in pd.DataFrame(cols).columns]],
                width="stretch",
                hide_index=True,
            )
    with tabs[2]:
        gr = ctx.get("graph_rag") or {}
        if gr.get("enabled"):
            gc1, gc2, gc3 = st.columns(3)
            gc1.metric("Graf Düğümü", gr.get("node_count", 0))
            gc2.metric("Graf Kenarı", gr.get("edge_count", 0))
            gc3.metric("Yayılım Süresi", f"{gr.get('duration_ms', 0)} ms")
            if gr.get("top_nodes"):
                st.write("**Etkin Alt-Graf Düğüm Skorları (PPR):**")
                st.dataframe(pd.DataFrame(gr["top_nodes"]), width="stretch", hide_index=True)
            if gr.get("subgraph_edges"):
                st.write("**Etkin Alt-Graf Kenarları:**")
                st.dataframe(pd.DataFrame(gr["subgraph_edges"]), width="stretch", hide_index=True)
        else:
            st.caption("Bilgi Grafı bu modda devre dışı (E0 modu veya Graph RAG kapalı).")
    with tabs[3]:
        rules = ctx.get("business_rules", [])
        if rules:
            for r in rules:
                st.markdown(f"- {r}")
        else:
            st.caption("İş kuralı kullanılmadı (E0 modu).")
    with tabs[4]:
        shots = ctx.get("few_shot_examples", [])
        if shots:
            for ex in shots:
                st.markdown(f"**{ex.get('id', '')}** · {ex.get('question', '')}")
                st.code(ex.get("sql", ""), language="sql")
        else:
            st.caption("Few-shot örnek kullanılmadı (E0 modu).")
    with tabs[5]:
        links = ctx.get("schema_links", [])
        if links:
            st.dataframe(pd.DataFrame(links), width="stretch", hide_index=True)
        else:
            st.caption("Eşleşen Türkçe kavram yok.")
    with tabs[6]:
        st.dataframe(pd.DataFrame(ctx.get("cb_trace", [])), width="stretch", hide_index=True)


def _render_comparison(results: dict[str, dict[str, Any]], catalog_data: dict[str, Any] | None = None) -> None:
    """E0/E1/E2 sonuçlarını üç sütunda yan yana gösterir."""
    st.subheader("🔍 E0 vs E1 vs E2 Karşılaştırması")
    cols = st.columns(3)
    for col, (mode, res) in zip(cols, results.items()):
        with col:
            with st.container(border=True):
                st.markdown(f"**{MODE_LABELS[mode]}**")
                status = res.get("status", "—")
                ok = status == "SQL_READY"
                st.markdown(theme.chip(status, "ok" if ok else "warn") + theme.chip(f"{res.get('elapsed', 0)} sn"), unsafe_allow_html=True)
                if res.get("sql"):
                    st.code(res["sql"], language="sql")
                    val = res.get("validation") or runtime.validate(res["sql"], catalog_data=catalog_data)
                    if val.get("valid"):
                        st.caption(f"✅ SQLGlot geçti · Tablolar: {', '.join(val.get('tables', []))}")
                    else:
                        st.caption(f"❌ {val.get('error', '')}")
                elif res.get("reason") or res.get("error"):
                    st.info(res.get("reason") or res.get("error"))

                ctx = res.get("context")
                if ctx:
                    tok = ctx.get("token_report", {})
                    st.caption(
                        f"Tablo: {len(ctx.get('schema', {}))} · Kural: {len(ctx.get('business_rules', []))} · "
                        f"Few-shot: {len(ctx.get('few_shot_examples', []))} · Token: {tok.get('estimated_input_tokens', '—')}"
                    )
                    if mode == "E2" and not _memo_used(ctx):
                        st.caption("⚠️ MeMo adapter yok → RAG kurallarına geri düştü.")

                if res.get("sql") and st.button("Bu SQL'i Seç", key=f"pick_{mode}", width="stretch"):
                    st.session_state.pending_sql = res["sql"]
                    st.session_state.pending_ctx = ctx
                    st.session_state.pending_gate = {"status": status, "reason": f"{MODE_LABELS[mode]} çıktısı seçildi; onaylayıp çalıştırabilirsiniz."}
                    st.session_state.mode = mode
                    st.session_state.sql_editor_rev += 1
                    st.rerun()

    # Bağlam farkları
    ctxs = {m: r.get("context") for m, r in results.items() if r.get("context")}
    if ctxs:
        with st.expander("🧠 Modlara göre Prompt & RAG bağlamını karşılaştır", expanded=False):
            mode_pick = st.radio("İncelenecek mod", list(ctxs.keys()), format_func=lambda m: MODE_LABELS[m], horizontal=True, key="cmp_ctx_mode")
            _render_context_panel(ctxs[mode_pick], key_prefix=f"cmp_{mode_pick}", catalog_data=catalog_data)

    # Üç SQL'i manuel onayla çalıştırıp sonuçları kıyasla
    valid_sqls = {m: r["sql"] for m, r in results.items() if r.get("sql") and runtime.validate(r["sql"], catalog_data=catalog_data)["valid"]}
    if valid_sqls:
        if st.button(f"✅ Geçerli {len(valid_sqls)} SQL'i Onayla, Çalıştır ve Sonuçları Kıyasla", type="primary"):
            exec_res: dict[str, Any] = {}
            for m, sql in valid_sqls.items():
                try:
                    exec_res[m] = runtime.execute(
                        sql,
                        dsn=_active_dsn(),
                        allow_demo=(not _active_dsn() and (catalog_data is None or catalog_data.get("schema") == "lab")),
                        catalog_data=catalog_data,
                    )
                except Exception as exc:  # noqa: BLE001
                    exec_res[m] = {"status": "ERROR", "error": str(exc), "rows": [], "columns": [], "row_count": 0, "source": "—"}
            st.session_state.compare_exec = exec_res

    exec_res = st.session_state.get("compare_exec")
    if exec_res:
        from kiyaslama.calistir import equal

        st.markdown("**Çalıştırma sonuçları**")
        modes = list(exec_res.keys())
        summary_rows = []
        for m in modes:
            r = exec_res[m]
            same_as = [o for o in modes if o != m and equal(r.get("rows", []), exec_res[o].get("rows", []), ordered=False)]
            summary_rows.append({
                "Mod": MODE_LABELS[m],
                "Durum": r.get("status"),
                "Satır": r.get("row_count", 0),
                "Kaynak": r.get("source"),
                "Aynı sonucu veren": ", ".join(same_as) or "—",
                "Hata": r.get("error", ""),
            })
        st.dataframe(pd.DataFrame(summary_rows), width="stretch", hide_index=True)
        rcols = st.columns(len(modes))
        for rc, m in zip(rcols, modes):
            with rc:
                st.caption(MODE_LABELS[m])
                r = exec_res[m]
                if r.get("rows"):
                    st.dataframe(pd.DataFrame(r["rows"], columns=r["columns"]), width="stretch", hide_index=True)
                else:
                    st.caption("Sonuç yok.")


def _push_history(
    question: str,
    mode: str,
    sql: str | None,
    status: str,
    row_count: int | None = None,
) -> None:
    """Oturum sorgu geçmişine yeni bir kayıt ekler (en yeni üstte, en fazla 25 kayıt)."""
    from datetime import datetime

    entry = {
        "time": datetime.now().strftime("%H:%M:%S"),
        "mode": mode,
        "question": question,
        "sql": sql or "",
        "status": status,
        "row_count": row_count,
    }
    history: list[dict[str, Any]] = st.session_state.get("query_history", [])
    history.insert(0, entry)
    st.session_state.query_history = history[:25]


def _render_live_rag_telemetry(ctx: dict[str, Any], mode_code: str) -> None:
    """4 RAG bileşeninin anlık işleyişini sayfanın üstünde canlı kartlar halinde gösterir."""
    if mode_code == "E0":
        st.caption("ℹ️ `E0` modunda gelişmiş RAG bileşenleri devre dışıdır (`E1` veya `E2` seçtiğinizde 4 RAG katmanı aktif işler).")
        return

    links = ctx.get("schema_links", [])
    rel_cols = ctx.get("relevant_columns", [])
    joins = ctx.get("join_plan", [])
    shots = ctx.get("few_shot_examples", [])
    backend = ctx.get("rag_backend", "e5_local")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        with st.container(border=True):
            st.markdown(theme.chip("RAG-01 · AKTİF", "ok"), unsafe_allow_html=True)
            st.markdown("**Schema Linking**")
            if links:
                phrases = ", ".join(f"`{l['phrase']}` ({l['match_mode']})" for l in links[:3])
                st.caption(f"{len(links)} kavram eşleşti: {phrases}")
            else:
                st.caption(f"Tablolar: {', '.join(ctx.get('selected_tables', [])) or '—'}")
    with c2:
        with st.container(border=True):
            badge = "e5_local + BM25 + RRF" if backend == "e5_local" else "Trigram + BM25 + RRF"
            st.markdown(theme.chip(f"RAG-02 · {badge}", "ok" if backend == "e5_local" else "warn"), unsafe_allow_html=True)
            st.markdown("**Hybrid Retrieval**")
            top_rrf = rel_cols[0]["rrf"] if rel_cols else 0
            st.caption(f"{len(rel_cols)} sütun sıralandı · En yüksek RRF: `{top_rrf}`")
    with c3:
        with st.container(border=True):
            st.markdown(theme.chip("RAG-03 · BFS AKTİF", "ok"), unsafe_allow_html=True)
            st.markdown("**Foreign Key Graph**")
            if joins:
                st.caption(f"{len(joins)} JOIN yolu: `{joins[0]}`" + (" ..." if len(joins) > 1 else ""))
            else:
                st.caption(f"Tek tablo / doğrudan erişim ({', '.join(ctx.get('selected_tables', []))})")
    with c4:
        with st.container(border=True):
            st.markdown(theme.chip("RAG-04 · AKTİF", "ok"), unsafe_allow_html=True)
            st.markdown("**Few-Shot Retrieval**")
            if shots:
                ids = ", ".join(f"`{s.get('id', '?')}`" for s in shots)
                st.caption(f"{len(shots)} benzer örnek seçildi: {ids}")
            else:
                st.caption("Bu şema için kayıtlı few-shot yok (⭐ ile ekleyebilirsiniz).")


def _heal_pending_sql(bad_sql: str, error: str, catalog_data: dict[str, Any], model: str, mode_code: str) -> None:
    """Düzenleyicideki (kullanıcının düzenlemiş olabileceği) SQL'i gerçek hata mesajıyla onarır."""
    eff_q = st.session_state.get("last_resolved_question") or st.session_state.question
    with st.spinner("Hatalı SQL ve hata mesajı modele geri besleniyor..."):
        healed = runtime.repair_sql(
            eff_q,
            bad_sql=bad_sql,
            error=error,
            ctx=st.session_state.get("pending_ctx"),
            catalog_data=catalog_data,
            model=model,
            ollama_url=runtime.DEFAULT_OLLAMA_URL,
            max_attempts=2,
            mode=mode_code,
        )
    st.session_state.pending_gate = healed
    st.session_state.last_exec_error = None
    if healed.get("sql"):
        st.session_state.pending_sql = healed["sql"]
        st.session_state.sql_editor_rev += 1
    st.rerun()


def query_lab() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    active_model = st.session_state.get("active_model", runtime.DEFAULT_MODEL)
    dsn = _active_dsn()

    # 02 — Veri Setleri Arası Sorgulama (Varsayılan kapalı, yalnızca onaylı ilişkiler)
    all_xrefs = datasets.list_cross_dataset_relations()
    related_schemas = sorted({
        (r["to_schema"] if r.get("from_schema") == active_schema else r.get("from_schema"))
        for r in all_xrefs
        if r.get("from_schema") == active_schema or r.get("to_schema") == active_schema
    })

    c_opt1, c_opt2, c_opt3 = st.columns([2, 2, 2])
    cross_enabled = c_opt1.checkbox(
        "🔗 Veri Setleri Arası Sorgulama",
        value=bool(st.session_state.get("cross_query_enabled", False)),
        key="cross_query_chk",
    )
    st.session_state.cross_query_enabled = cross_enabled

    selected_cross: list[str] = []
    if cross_enabled:
        if not related_schemas:
            st.warning(
                f"`{active_schema}` için onaylanmış çapraz veri seti ilişkisi yok. "
                "Önce `08 · PostgreSQL Veri Merkezi` ekranından açık ilişki tanımlayın."
            )
            st.session_state.cross_selected_schemas = []
        else:
            prev_cross = [s for s in st.session_state.get("cross_selected_schemas", []) if s in related_schemas]
            selected_cross = st.multiselect(
                "Dahil Edilecek İlişkili Veri Setleri",
                related_schemas,
                default=prev_cross or related_schemas[:1],
                key="cross_schemas_multi",
            )
            st.session_state.cross_selected_schemas = selected_cross
    else:
        st.session_state.cross_selected_schemas = []

    if cross_enabled and selected_cross:
        active_cat = runtime.build_cross_schema_catalog(active_schema, selected_cross, dsn=dsn)
    else:
        active_cat = runtime.live_catalog(dsn=dsn, schema=active_schema)

    followup_enabled = c_opt2.checkbox(
        "💬 Takip Bağlamı (Son 3 Tur)",
        value=bool(st.session_state.get("followup_enabled", True)),
        key="followup_enabled_chk",
    )
    st.session_state.followup_enabled = followup_enabled

    require_approval = c_opt3.checkbox(
        "🛡️ Çalıştırmadan önce onay iste",
        value=bool(st.session_state.get("require_approval", True)),
        key="require_approval_chk",
    )
    st.session_state.require_approval = require_approval

    scope_key = f"{dsn or 'local'}::{active_schema}::{cross_enabled}::{','.join(sorted(selected_cross))}"
    preset_qs = rag.sample_questions_for_catalog(active_cat)
    if st.session_state.get("last_scope_key") != scope_key:
        st.session_state.last_scope_key = scope_key
        st.session_state.conversation_turns = []
        st.session_state.last_resolved_question = ""
        st.session_state.pending_clarification = None
        if not st.session_state.get("auto_preview_trigger"):
            st.session_state.question = preset_qs[0]
            st.session_state.pending_sql = None
            st.session_state.pending_ctx = None
            st.session_state.pending_gate = None
            st.session_state.sql_explanation = None

    _page_header(
        "12",
        "Türkçe Sorgu Laboratuvarı (L6–L7)",
        f"Aktif Şema: `{active_schema}` ({len(active_cat.get('tables', {}))} tablo) · Model: `{active_model}` · "
        + ("Çapraz Şema Açık" if (cross_enabled and selected_cross) else "İzole Veri Seti"),
    )

    # Takip bağlamı durum çubuğu
    turns: list[dict[str, Any]] = st.session_state.get("conversation_turns", [])
    if followup_enabled:
        fc_a, fc_b = st.columns([4, 1])
        fc_a.caption(f"💬 Aktif konuşma bağlamı: **{len(turns)} / 3 tur** (`{active_schema}` için saklanıyor)")
        if fc_b.button("🆕 Yeni Konuşma", key="clear_conv_btn", width="stretch"):
            st.session_state.conversation_turns = []
            st.session_state.last_resolved_question = ""
            st.session_state.pending_sql = None
            st.session_state.pending_ctx = None
            st.session_state.pending_gate = None
            st.rerun()
        if turns:
            with st.expander(f"Konuşma Bağlamındaki Turlar ({len(turns)})", expanded=False):
                for idx_t, t in enumerate(turns, start=1):
                    st.markdown(f"**Tur {idx_t}:** {t.get('resolved_question', t.get('original_question', ''))}")
                    st.code(t.get("sql", ""), language="sql")

    mode_options = ["E0 (Yalnız Qwen)", "E1 (Qwen + RAG)", "E2 (Qwen + RAG + MeMo)"]
    mode_codes = ["E0", "E1", "E2"]
    curr_idx = mode_codes.index(st.session_state.mode) if st.session_state.mode in mode_codes else 1
    mc_left, mc_right = st.columns([2, 1])
    mode = mc_left.radio("Deney Modu", mode_options, index=curr_idx, horizontal=True, key="query_mode_radio")
    mode_code = mode.split()[0]
    st.session_state.mode = mode_code

    router_opts = ["auto", "direct", "thinking"]
    r_idx = router_opts.index(st.session_state.get("router_mode", "auto"))
    router_choice = mc_right.selectbox(
        "Hibrit Mod Yönlendiricisi",
        router_opts,
        index=r_idx,
        format_func=lambda x: {"auto": "Otomatik (Direct / Thinking)", "direct": "Direct (Hızlı)", "thinking": "Thinking (Derin)"}[x],
        key="query_router_select",
    )
    st.session_state.router_mode = router_choice

    live_ctx = st.session_state.get("pending_ctx")
    if (
        not live_ctx
        or live_ctx.get("question") != st.session_state.question
        or live_ctx.get("schema_name") != active_schema
        or live_ctx.get("mode") != mode_code
    ):
        if st.session_state.question.strip():
            live_ctx = rag.retrieve(st.session_state.question, live_schema=active_cat, mode=mode_code)
    if live_ctx:
        _render_live_rag_telemetry(live_ctx, mode_code)

    q = st.text_area("Türkçe Sorunuz", value=st.session_state.question, height=90)
    st.session_state.question = q

    if st.session_state.get("last_resolved_question") and st.session_state["last_resolved_question"] != q.strip():
        st.info(f"🔄 **Netleştirilmiş Güncel Soru:** {st.session_state['last_resolved_question']}")

    t_hints = temporal.resolve_temporal(q)
    if t_hints:
        st.info("📅 **Göreli Tarih Çözümleme:** " + " | ".join(f"`{h['expression']}` → `{h['start']} .. {h['end']}`" for h in t_hints))

    cols = st.columns(len(preset_qs))
    for i, pq in enumerate(preset_qs):
        if cols[i].button(f"Örnek {i+1}", key=f"preset_{i}"):
            st.session_state.question = pq
            st.session_state.pending_sql = None
            st.session_state.sql_explanation = None
            st.session_state.last_resolved_question = ""
            st.session_state.sql_editor_rev += 1
            st.rerun()

    triggered = st.session_state.pop("auto_preview_trigger", False)
    btn_gen, btn_cmp, btn_clr = st.columns([2, 2, 1])
    gen_clicked = btn_gen.button("SQL Üret ve Önizle (Çalıştırmaz)", type="primary", width="stretch")
    cmp_clicked = btn_cmp.button("🔍 E0 vs E1 vs E2 Yan Yana Karşılaştır", width="stretch")
    clr_clicked = btn_clr.button("🧹 Temizle", width="stretch")

    if clr_clicked:
        st.session_state.question = ""
        st.session_state.pending_sql = None
        st.session_state.pending_ctx = None
        st.session_state.pending_gate = None
        st.session_state.sql_explanation = None
        st.session_state.last_resolved_question = ""
        st.session_state.compare_results = None
        st.session_state.compare_exec = None
        st.session_state.last_result = None
        st.session_state.sql_editor_rev += 1
        st.rerun()

    if cmp_clicked:
        st.session_state.compare_results = _run_comparison(q, catalog_data=active_cat, model=active_model)
        st.session_state.compare_question = q
        st.session_state.compare_exec = None

    if gen_clicked or triggered:
        st.session_state.sql_explanation = None
        t_start = time.perf_counter()
        services = runtime.check_services(dsn=dsn)
        active_turns = turns if followup_enabled else []
        f_res = conv_ctx.resolve_followup(
            q,
            active_turns,
            model=active_model,
            ollama_url=runtime.DEFAULT_OLLAMA_URL if services["ollama"] else None,
            catalog_data=active_cat,
        )
        eff_question = f_res["resolved_question"]
        st.session_state.last_resolved_question = eff_question if f_res["is_followup"] else ""

        val_matches = runtime.search_cell_values(eff_question, active_cat, dsn=dsn) if services["postgres"] else []
        # Kapı tek kez çalışır: SUSPECT sorular Ollama açıksa LLM denetimine gider (fail-closed korunur).
        gate = runtime.inspect_question(
            eff_question,
            catalog_data=active_cat,
            use_llm_fallback=bool(services["ollama"]) and not f_res["is_followup"],
            model=active_model,
            ollama_url=runtime.DEFAULT_OLLAMA_URL,
            has_followup_context=f_res["is_followup"],
            konusma_turlari=active_turns if f_res["is_followup"] else [],
            hucre_eslesmeleri=val_matches,
        )
        st.session_state.pending_gate = gate
        if gate["status"] != "OK":
            st.session_state.pending_sql = None
            st.session_state.pending_ctx = None
            st.session_state.pending_clarification = {
                "original_question": q,
                "kategori": gate.get("kategori", "genel"),
                "reason": gate.get("reason", ""),
                "options": gate.get("clarification_options", []),
                "kaynak": gate.get("kaynak", "kural_kapisi"),
            } if gate["status"] == "NEEDS_CLARIFICATION" else None
            dur_ms = int((time.perf_counter() - t_start) * 1000)
            query_hist.append_record(
                question=q, dataset=active_schema, schema=active_schema, model=active_model,
                status=gate["status"], rag_used=mode_code != "E0", duration_ms=dur_ms,
                approval_status="engellendi", error_category=gate.get("route", ""),
            )
        else:
            st.session_state.pending_clarification = None
            if services["ollama"]:
                with st.spinner(f"`{active_model}` `{active_schema}` şeması için SQL üretiyor..."):
                    gen = runtime.generate_checked(
                        eff_question,
                        mode=mode_code,
                        catalog_data=active_cat,
                        model=active_model,
                        auto_repair=False,
                        router_override=router_choice,
                        value_matches=val_matches,
                        conversation_history=active_turns if f_res["is_followup"] else None,
                        gate_result=gate,
                    )
                dur_ms = int((time.perf_counter() - t_start) * 1000)
                st.session_state.pending_gate = gen
                st.session_state.pending_sql = gen.get("sql")
                st.session_state.pending_ctx = gen.get("context")
                st.session_state.sql_editor_rev += 1
                query_hist.append_record(
                    question=q,
                    dataset=", ".join([active_schema, *selected_cross]) if selected_cross else active_schema,
                    schema=active_schema,
                    model=active_model,
                    status=gen.get("status", "—"),
                    sql=gen.get("sql", ""),
                    tables=(gen.get("validation") or {}).get("tables", []),
                    rag_used=mode_code != "E0",
                    memo_used=_memo_used(gen.get("context")),
                    duration_ms=dur_ms,
                    repair_count=max(0, int(gen.get("attempts", 1)) - 1),
                    approval_status="onay_bekliyor" if gen.get("sql") else "reddedildi",
                    error_category=gen.get("reason", "") if not gen.get("sql") else "",
                )
            else:
                ctx = rag.retrieve(eff_question, live_schema=active_cat, mode=mode_code)
                st.session_state.pending_ctx = ctx
                q_norm = knowledge.normalized(eff_question)
                matched = next(
                    (s for s in scenarios_100.scenarios_100() if active_schema == "lab" and knowledge.normalized(s["question"]) == q_norm and s["reference_sql"]),
                    None,
                )
                dur_ms = int((time.perf_counter() - t_start) * 1000)
                if matched:
                    st.session_state.pending_sql = matched["reference_sql"]
                    st.session_state.last_chart = matched.get("chart", "bar")
                    st.session_state.pending_gate = {"status": "DEMO_REFERENCE", "reason": "Ollama kapalı; referans SQL önizleniyor."}
                    st.session_state.sql_editor_rev += 1
                    query_hist.append_record(
                        question=q, dataset=active_schema, schema=active_schema, model=active_model,
                        status="DEMO_REFERENCE", sql=matched["reference_sql"], duration_ms=dur_ms,
                        approval_status="onay_bekliyor",
                    )
                else:
                    st.session_state.pending_sql = None
                    st.session_state.pending_gate = {"status": "MODEL_UNAVAILABLE", "reason": "Aktif LLM (Ollama) kapalı; serbest soru için yerel model gerekir."}
                    query_hist.append_record(
                        question=q, dataset=active_schema, schema=active_schema, model=active_model,
                        status="MODEL_UNAVAILABLE", duration_ms=dur_ms, approval_status="basarisiz",
                        error_category="MODEL_UNAVAILABLE",
                    )

    gate_info = st.session_state.pending_gate
    if gate_info:
        chips_html = theme.chip(gate_info["status"], "ok" if gate_info["status"] in {"SQL_READY", "DEMO_REFERENCE"} else "warn")
        r_info = gate_info.get("router")
        if r_info:
            chips_html += theme.chip(f"Router: {r_info.get('mode', '').upper()}", "ok" if r_info.get("mode") == "direct" else "")
        st.write("Durum:", chips_html, unsafe_allow_html=True)
        if r_info and r_info.get("reason"):
            st.caption(f"🧭 {r_info['reason']}")
        if gate_info.get("reason"):
            st.info(gate_info["reason"])
        if gate_info.get("status") == "NEEDS_CLARIFICATION":
            with st.container(border=True):
                kat_lbl = gate_info.get("kategori", "genel") or "genel"
                kaynak_lbl = "Hibrit Model Denetimi" if "llm" in str(gate_info.get("kaynak", "")) else "Kural Kapısı"
                st.subheader(f"❓ Netleştirme Gerekli · `{kat_lbl}` ({kaynak_lbl})")
                st.write(gate_info.get("reason", "Lütfen sorunuzu biraz daha netleştirin."))
                opts = gate_info.get("clarification_options") or []
                if opts:
                    st.caption("Aktif veri setinden seçebileceğiniz gerçek seçenekler:")
                    opt_cols = st.columns(len(opts))
                    for idx_o, opt_txt in enumerate(opts):
                        if opt_cols[idx_o].button(opt_txt, key=f"clarify_opt_{idx_o}", width="stretch"):
                            base_q = (st.session_state.get("pending_clarification") or {}).get("original_question") or q
                            st.session_state.question = soru_tamamlama.tamamla(base_q, opt_txt, kategori=kat_lbl)
                            st.session_state.pending_clarification = None
                            st.session_state.auto_preview_trigger = True
                            st.rerun()

                cf1, cf2 = st.columns([4, 1])
                dyn_ph = f"Örn: {opts[0]}" if opts else "Örn: Kullanmak istediğiniz ölçüt, tablo veya dönem"
                free_ans = cf1.text_input(
                    "Veya serbest metinle netleştirme cevabı yazın",
                    placeholder=dyn_ph,
                    key="clarify_free_text",
                )
                if cf2.button("✅ Cevabı Uygula", key="clarify_free_btn", width="stretch") and free_ans.strip():
                    base_q = (st.session_state.get("pending_clarification") or {}).get("original_question") or q
                    st.session_state.question = soru_tamamlama.tamamla(base_q, free_ans.strip(), kategori=kat_lbl)
                    st.session_state.pending_clarification = None
                    st.session_state.auto_preview_trigger = True
                    st.rerun()

    if st.session_state.pending_sql:
        with st.container(border=True):
            st.subheader("🛡️ SQL Önizleme ve İnsan Onayı Kartı")
            edited_sql = st.text_area(
                "Üretilen SQL (Düzenlerseniz tüm güvenlik ve EXPLAIN denetimleri yeniden çalışır)",
                value=st.session_state.pending_sql,
                height=130,
                key=f"sql_editor_{st.session_state.sql_editor_rev}",
            )

            # Otomatik SQLGlot önizleme özeti (ek LLM çağrısı yapmaz)
            preview = runtime.summarize_sql_preview(edited_sql, catalog_data=active_cat, ctx=st.session_state.get("pending_ctx"))
            val = runtime.validate(edited_sql, catalog_data=active_cat)
            custom_rules = active_cat.get("business_rules", []) if active_schema != "lab" else None
            lint_warnings = rule_linter.lint_sql(st.session_state.question, edited_sql, schema_name=active_schema, custom_rules=custom_rules)
            explain_res = runtime.explain_cost_check(edited_sql, dsn=dsn) if val["valid"] else {"checked": False, "ok": False}

            st.markdown(f"**Orijinal Soru:** {st.session_state.question}")
            st.markdown(f"**Türkçe Amaç Açıklaması:** {preview['purpose_tr']}")

            pm1, pm2, pm3, pm4 = st.columns(4)
            pm1.metric("Veri Setleri", ", ".join(preview["datasets"]) or active_schema)
            pm2.metric("Tablolar", len(preview["tables"]))
            pm3.metric("Erişim Modu", "SALT OKUNUR")
            pm4.metric("EXPLAIN Maliyet", f"{explain_res.get('total_cost')}" if explain_res.get("checked") else "—")

            st.caption(
                f"**Tablolar:** {', '.join(f'`{t}`' for t in preview['tables']) or '—'} | "
                f"**JOIN:** {', '.join(f'`{j}`' for j in preview['joins']) or 'Yok'} | "
                f"**KPI:** {', '.join(f'`{k}`' for k in preview['kpis']) or 'Yok'}"
            )
            if preview["filters"] or preview["date_ranges"]:
                st.caption(
                    f"**Filtreler:** {', '.join(f'`{f}`' for f in preview['filters']) or 'Yok'} | "
                    f"**Tarih Aralıkları:** {', '.join(f'`{d}`' for d in preview['date_ranges']) or 'Yok'}"
                )

            with st.expander("📋 Kopyalanabilir SQL ve Ayrıntılı Sütunlar", expanded=False):
                st.code(edited_sql, language="sql")
                st.write("**Sütunlar:**", ", ".join(preview["columns"]) or "—")

            t1, t2, t3, t4, t5 = st.columns(5)
            if t1.button("✨ Biçimlendir", width="stretch"):
                st.session_state.pending_sql = runtime.format_sql(edited_sql)
                st.session_state.sql_editor_rev += 1
                st.rerun()
            if t2.button("📝 Türkçe Açıkla", width="stretch"):
                st.session_state.sql_explanation = runtime.explain_sql_tr(edited_sql)
            if t3.button("🔄 Yeniden Üret", width="stretch"):
                st.session_state.auto_preview_trigger = True
                st.rerun()
            if t4.button("⭐ Few-Shot Kaydet", width="stretch"):
                if not val["valid"]:
                    st.error(f"Geçersiz SQL havuza kaydedilemez: {val['error']}")
                else:
                    fs_question = st.session_state.get("last_resolved_question") or st.session_state.question
                    if active_schema == "lab" and not cross_enabled:
                        saved = knowledge.append_few_shot(
                            question=fs_question,
                            sql=edited_sql,
                            tables=val.get("tables", []),
                            tags=["user_saved", active_schema, mode_code.lower()],
                        )
                    else:
                        # Özel şema örnekleri lab havuzunu (data/few_shot.jsonl) kirletmesin
                        saved = profiles.add_profile_few_shot(active_schema, fs_question, edited_sql, tables=val.get("tables", []))
                    favs: list[dict[str, Any]] = st.session_state.get("favorites", [])
                    if not any(f["question"] == st.session_state.question and f["sql"] == edited_sql for f in favs):
                        favs.insert(0, {"question": st.session_state.question, "sql": edited_sql, "mode": mode_code})
                        st.session_state.favorites = favs[:25]
                    st.success(f"Kaydedildi: `{saved['record']['id']}`.") if saved["saved"] else st.warning(saved["reason"])
            if t5.button("❌ İptal Et", width="stretch"):
                query_hist.append_record(
                    question=st.session_state.question, dataset=active_schema, schema=active_schema,
                    model=active_model, status="CANCELLED", sql=edited_sql, tables=preview["tables"],
                    rag_used=mode_code != "E0", approval_status="iptal_edildi",
                )
                st.session_state.pending_sql = None
                st.session_state.pending_gate = {"status": "CANCELLED", "reason": "Sorgu çalıştırılmadan kullanıcı tarafından iptal edildi."}
                st.rerun()

            if st.session_state.get("sql_explanation"):
                with st.container(border=True):
                    st.markdown("**📝 SQL Türkçe Özeti**")
                    for bullet in st.session_state.sql_explanation:
                        st.markdown(f"- {bullet}")

            for lw in lint_warnings:
                st.warning(f"⚠️ **İş Kuralı Denetçisi ({lw['code']}):** {lw['message']}")

            if val["valid"]:
                st.success(f"SQLGlot Güvenlik ve Şema Doğrulaması: GEÇTİ (`{active_schema}` · Salt okunur SELECT)")
                if explain_res.get("checked"):
                    if explain_res["ok"]:
                        st.caption(
                            f"🛡️ **EXPLAIN Planı:** `{explain_res['node_type']}` · "
                            f"Tahmini Maliyet: `{explain_res['total_cost']}` · Tahmini Satır: `{explain_res['plan_rows']}`"
                        )
                    else:
                        st.error(f"⛔ EXPLAIN Maliyet Kapısı: {explain_res['warning']}")

                should_exec = (not require_approval and gen_clicked) or st.button(
                    "✅ Onayla ve Çalıştır →", type="primary", disabled=not explain_res.get("ok", True), key="approve_exec_btn"
                )
                if should_exec and explain_res.get("ok", True):
                    t_exec = time.perf_counter()
                    try:
                        res = runtime.execute(
                            edited_sql,
                            dsn=dsn,
                            allow_demo=(active_schema == "lab" and not dsn),
                            catalog_data=active_cat,
                        )
                        exec_ms = int((time.perf_counter() - t_exec) * 1000)
                        st.session_state.last_result = res
                        st.session_state.last_sql = edited_sql
                        st.session_state.last_question = st.session_state.question
                        st.session_state.last_schema = active_schema
                        query_hist.append_record(
                            question=st.session_state.question,
                            dataset=", ".join(preview["datasets"]) or active_schema,
                            schema=active_schema,
                            model=active_model,
                            status=res["status"],
                            sql=edited_sql,
                            tables=preview["tables"],
                            rag_used=mode_code != "E0",
                            memo_used=_memo_used(st.session_state.get("pending_ctx")),
                            duration_ms=exec_ms,
                            row_count=res["row_count"],
                            approval_status="onaylandi" if require_approval else "otomatik_onay",
                        )
                        if followup_enabled and res["status"] in {"ANSWERED", "NO_DATA"}:
                            eff_q = st.session_state.get("last_resolved_question") or st.session_state.question
                            turn = conv_ctx.make_turn_record(
                                original_question=st.session_state.question,
                                resolved_question=eff_q,
                                sql=edited_sql,
                                preview_info=preview,
                                datasets=preview["datasets"],
                                kpis=preview["kpis"],
                            )
                            st.session_state.conversation_turns = conv_ctx.append_turn(turns, turn)
                        st.success(f"Sorgu çalıştırıldı ({res['source']}) — {res['row_count']} satır döndü ({exec_ms} ms).")
                    except Exception as exc:
                        exec_ms = int((time.perf_counter() - t_exec) * 1000)
                        query_hist.append_record(
                            question=st.session_state.question, dataset=active_schema, schema=active_schema,
                            model=active_model, status="ERROR", sql=edited_sql, tables=preview["tables"],
                            duration_ms=exec_ms, approval_status="hatali", error_category="EXECUTION_ERROR",
                        )
                        # Yalnızca gerçek SQL hataları onarılabilir; bağlantı hatası model işi değildir.
                        if isinstance(exc, runtime.QueryExecutionError):
                            st.session_state.last_exec_error = {"sql": edited_sql, "error": str(exc)}
                        st.error(f"Sorgu çalıştırma hatası: {exc}")

                exec_err = st.session_state.get("last_exec_error")
                if exec_err and exec_err.get("sql") == edited_sql:
                    if st.button("🩹 Çalıştırma Hatasını Onar (hata mesajı modele verilir · Max 2 Deneme)", key="exec_heal_btn"):
                        _heal_pending_sql(edited_sql, exec_err["error"], active_cat, active_model, mode_code)
            else:
                st.error(f"SQLGlot Doğrulama Hatası: {val['error']}")
                if st.button("🩹 Otomatik Onar (Self-Healing · Max 2 Deneme)", key="self_heal_btn"):
                    _heal_pending_sql(edited_sql, val["error"], active_cat, active_model, mode_code)

    if st.session_state.get("pending_ctx"):
        with st.expander(f"🧠 Kullanılan RAG & Prompt'u Göster (CB01–CB12) · Mod {st.session_state.pending_ctx.get('mode', mode_code)}", expanded=False):
            _render_context_panel(st.session_state.pending_ctx, key_prefix="main", catalog_data=active_cat)

    if st.session_state.get("compare_results") and st.session_state.get("compare_question") == q:
        _render_comparison(st.session_state.compare_results, catalog_data=active_cat)

    # İki Ollama Modelini (ör. qwen3.5:4b vs hati-glint-sql) Yan Yana Karşılaştır
    avail_models = runtime.list_ollama_models()
    with st.expander("⚖️ İki Modeli Yan Yana Karşılaştır (Örn: qwen3.5:4b vs hati-glint-sql)", expanded=False):
        if len(avail_models) < 2:
            st.info(
                "Şu an Ollama'da yalnızca 1 model görünüyor. İkinci bir model (ör. `hati-glint-sql`) "
                "eklediğinizde burada aynı soruda iki modeli yan yana kıyaslayabilirsiniz."
            )
        else:
            mc1, mc2, mc3 = st.columns([2, 2, 1])
            m_a = mc1.selectbox("Model A", avail_models, index=0, key="cmp_model_a")
            default_b = 1 if len(avail_models) > 1 else 0
            m_b = mc2.selectbox("Model B", avail_models, index=default_b, key="cmp_model_b")
            if mc3.button("Kıyasla", type="primary", key="run_model_ab_btn", width="stretch"):
                st.session_state.model_compare_results = _run_model_ab(
                    q, mode=mode_code, model_a=m_a, model_b=m_b, catalog_data=active_cat
                )
                st.session_state.model_compare_question = q

        ab_res = st.session_state.get("model_compare_results")
        if ab_res and st.session_state.get("model_compare_question") == q:
            ab_cols = st.columns(len(ab_res))
            for col, (m_name, m_out) in zip(ab_cols, ab_res.items()):
                with col:
                    with st.container(border=True):
                        st.markdown(f"**`{m_name}`**")
                        st.markdown(
                            theme.chip(m_out.get("status", "—"), "ok" if m_out.get("status") == "SQL_READY" else "warn")
                            + theme.chip(f"{m_out.get('elapsed', 0)} sn"),
                            unsafe_allow_html=True,
                        )
                        if m_out.get("sql"):
                            st.code(m_out["sql"], language="sql")
                            if st.button("Bu SQL'i Seç", key=f"pick_ab_{m_name}", width="stretch"):
                                st.session_state.pending_sql = m_out["sql"]
                                st.session_state.pending_ctx = m_out.get("context")
                                st.session_state.pending_gate = {"status": m_out["status"], "reason": f"`{m_name}` çıktısı seçildi."}
                                st.session_state.sql_editor_rev += 1
                                st.rerun()
                        elif m_out.get("reason") or m_out.get("error"):
                            st.info(m_out.get("reason") or m_out.get("error"))

    if st.session_state.last_result and st.session_state.last_question == st.session_state.question:
        res = st.session_state.last_result
        st.subheader(f"Sorgu Sonucu ({res['source']})")
        if res["rows"]:
            res_df = pd.DataFrame(res["rows"], columns=res["columns"])
            intel = result_intel.analyze_results(st.session_state.question, res_df, st.session_state.last_sql or "", schema_name=active_schema)
            if intel.get("summary_lines"):
                with st.container(border=True):
                    st.markdown("**📊 Veriye Dayalı Türkçe Özet**")
                    for line in intel["summary_lines"]:
                        st.markdown(f"- {line}")
                    for warn in intel.get("warnings", []):
                        st.warning(warn)
            fig = result_intel.build_plotly_figure(res_df, chart_type="auto")
            if fig is not None:
                st.plotly_chart(fig, width="stretch")
            st.dataframe(res_df, width="stretch", hide_index=True)
        else:
            st.info("Sorgu geçerli ancak eşleşen kayıt bulunamadı (NO_DATA).")

        # Geri Bildirim Döngüsü (Doğru / Hatalı + Few-Shot Terfisi)
        fb_c1, fb_c2, fb_c3 = st.columns([1, 1, 2])
        if fb_c1.button("👍 Doğru (Few-Shot'a Ekle)", key="fb_good_btn", width="stretch"):
            fb_res = feedback.record_feedback(
                question=st.session_state.get("last_resolved_question") or st.session_state.question,
                sql=st.session_state.last_sql or "",
                schema_name=active_schema,
                mode=mode_code,
                model=active_model,
                is_correct=True,
                promote_to_few_shot=True,
                tables=runtime.validate(st.session_state.last_sql or "", catalog_data=active_cat).get("tables", []),
            )
            prom = fb_res.get("promoted") or {}
            msg = "Geri bildirim kaydedildi."
            if prom.get("saved"):
                msg += f" Few-Shot havuzuna eklendi (`{prom['record']['id']}`)."
            st.success(msg)
        if fb_c2.button("👎 Hatalı İşaretle", key="fb_bad_btn", width="stretch"):
            feedback.record_feedback(
                question=st.session_state.question,
                sql=st.session_state.last_sql or "",
                schema_name=active_schema,
                mode=mode_code,
                model=active_model,
                is_correct=False,
                promote_to_few_shot=False,
            )
            st.warning("Hatalı sonuç geri bildirimi `outputs/feedback.jsonl` dosyasına kaydedildi.")
        fb_stats = feedback.feedback_stats()
        fb_c3.caption(f"Toplam geri bildirim: {fb_stats['total']} (👍 {fb_stats['correct']} · 👎 {fb_stats['incorrect']})")

    # Kalıcı Sorgu Geçmişi (outputs/sorgu_gecmisi.jsonl) & Favoriler
    all_hist = query_hist.load_records(limit=200)
    favs = st.session_state.get("favorites", [])
    with st.expander(f"📋 Kalıcı Sorgu Geçmişi ({len(all_hist)}) & Favoriler ({len(favs)})", expanded=False):
        htab, ftab = st.tabs(["Kalıcı Geçmiş (JSONL)", "Oturum Favorileri"])
        with htab:
            hf1, hf2, hf3 = st.columns([2, 2, 3])
            schema_opts = ["ALL"] + sorted({r.get("schema", "lab") for r in all_hist})
            status_opts = ["ALL", "ANSWERED", "NO_DATA", "REJECTED", "NEEDS_CLARIFICATION", "CANCELLED", "ERROR", "MODEL_UNAVAILABLE"]
            f_schema = hf1.selectbox("Veri Seti Filtresi", schema_opts, key="hist_schema_filter")
            f_status = hf2.selectbox("Durum Filtresi", status_opts, key="hist_status_filter")
            f_search = hf3.text_input("Geçmişte Ara", placeholder="soru, tablo veya SQL...", key="hist_search_input")

            filtered_hist = query_hist.load_records(schema_filter=f_schema, status_filter=f_status, search=f_search, limit=50)
            if all_hist:
                if not st.session_state.get("confirm_clear_history"):
                    if st.button("🗑️ Tüm Geçmişi Temizle", key="ask_clear_hist_btn"):
                        st.session_state.confirm_clear_history = True
                        st.rerun()
                else:
                    cc1, cc2 = st.columns(2)
                    if cc1.button("⚠️ Evet, Kalıcı Geçmişi Sil", type="primary", key="confirm_clear_hist_btn"):
                        query_hist.clear_all_records()
                        st.session_state.confirm_clear_history = False
                        st.rerun()
                    if cc2.button("Vazgeç", key="cancel_clear_hist_btn"):
                        st.session_state.confirm_clear_history = False
                        st.rerun()

            if not filtered_hist:
                st.caption("Seçilen filtreye uyan kalıcı sorgu kaydı bulunamadı.")
            else:
                for item in filtered_hist:
                    rid = item.get("id", "")
                    rows_txt = f" · {item['row_count']} satır" if item.get("row_count") is not None else ""
                    dur_txt = f" · {item.get('duration_ms', 0)} ms"
                    c_info, c_r, c_d = st.columns([5, 1, 1])
                    c_info.markdown(
                        f"`{item.get('timestamp', '')}` **{item.get('schema', '')}** · `{item.get('status', '')}`{rows_txt}{dur_txt} — {item.get('question', '')}"
                    )
                    if c_r.button("↩️ Yükle", key=f"restore_hist_{rid}"):
                        st.session_state.question = item.get("question", "")
                        st.session_state.pending_sql = item.get("sql") or None
                        st.session_state.sql_explanation = None
                        st.session_state.sql_editor_rev += 1
                        if query_hist.has_masked_placeholders(item.get("question", "")) or query_hist.has_masked_placeholders(item.get("sql", "")):
                            st.session_state.pending_gate = {
                                "status": "MASKED_RESTORE",
                                "reason": "Geçmiş kayıtta maskelenmiş (`***`) değerler var; çalıştırmadan önce ilgili değerleri yeniden girin. Güncel şema ve EXPLAIN denetimleri yeniden uygulanır.",
                            }
                        else:
                            st.session_state.pending_gate = {
                                "status": "RESTORED",
                                "reason": "Geçmiş sorgu düzenleyiciye yüklendi (otomatik çalıştırılmaz). Güncel şema ve EXPLAIN denetimi yeniden uygulandı.",
                            }
                        st.rerun()
                    if c_d.button("🗑️", key=f"del_hist_{rid}"):
                        query_hist.delete_record(rid)
                        st.rerun()
        with ftab:
            if not favs:
                st.caption("Henüz favori eklenmedi. '⭐ Few-Shot Havuzuna Kaydet' düğmesini kullanabilirsiniz.")
            else:
                for idx, item in enumerate(favs):
                    c_info, c_act = st.columns([5, 1])
                    c_info.markdown(f"⭐ **{item['mode']}** — {item['question']}")
                    if c_act.button("↩️ Geri Yükle", key=f"restore_fav_{idx}"):
                        st.session_state.question = item["question"]
                        st.session_state.pending_sql = item["sql"]
                        st.session_state.mode = item["mode"]
                        st.session_state.sql_explanation = None
                        st.session_state.sql_editor_rev += 1
                        st.rerun()


def query_flow() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    active_cat = runtime.live_catalog(dsn=_active_dsn(), schema=active_schema)
    _page_header("13", "Sorgu Akışı (L0–L9)", f"Aktif şema (`{active_schema}`) katman bazlı işlem izi ve Context Builder 2.0 adımları.")
    ctx = st.session_state.pending_ctx or rag.retrieve(st.session_state.question, live_schema=active_cat, mode=st.session_state.mode)
    steps = [
        ("L0–L1", "Veri & PostgreSQL", f"Şema: {ctx['schema_name']} | Tablolar: {', '.join(ctx['selected_tables'])}"),
        ("L2–L3", "Türkçe NLP & RAG", f"Kavram: {len(ctx['schema_links'])} | Sütun: {len(ctx['relevant_columns'])} | Few-shot: {len(ctx['few_shot_examples'])}"),
        ("L4–L5", "MeMo & Context Builder 2.0", f"Mod: {ctx['mode']} | Token: {ctx['token_report'].get('estimated_input_tokens')} / {ctx['token_report'].get('input_budget_tokens')}"),
        ("L6–L7", "Qwen3.5-4B & SQLGlot", st.session_state.last_sql or st.session_state.pending_sql or "Henüz SQL üretilmedi."),
        ("L8–L9", "Yürütme & Kanıt", f"Sonuç satırı: {st.session_state.last_result['row_count']}" if st.session_state.last_result else "Henüz çalıştırılmadı."),
    ]
    for code, title, detail in steps:
        with st.expander(f"{code} · {title}", expanded=True):
            st.write(detail)
    st.subheader("Context Builder 2.0 (CB01–CB12) İz Kayıtları")
    st.dataframe(pd.DataFrame(ctx["cb_trace"]), width="stretch", hide_index=True)


def analysis_reports() -> None:
    _page_header("14", "Analiz ve Raporlar (F08 · Result Intelligence)", "Dinamik tablo, Plotly grafik, veriye dayalı Türkçe yorum ve CSV / PDF / SQL dışa aktarma.")
    res = st.session_state.last_result
    if not res:
        st.info("Henüz çalıştırılmış bir sorgu sonucu yok. '12 · Türkçe Sorgu Laboratuvarı' üzerinden bir sorguyu onaylayıp çalıştırın.")
        return

    schema_name = st.session_state.get("last_schema") or st.session_state.get("active_schema", "lab")
    df = pd.DataFrame(res["rows"], columns=res["columns"])
    st.subheader(st.session_state.last_question or "Sorgu Sonucu")
    st.caption(f"Şema: `{schema_name}` · Veri kaynağı: {res['source']} · Satır sayısı: {res['row_count']}")

    intel = result_intel.analyze_results(
        st.session_state.last_question or "",
        df,
        st.session_state.last_sql or "",
        schema_name=schema_name,
        truncated=bool(res.get("truncated", False)),
        row_limit=int(res.get("row_limit", 1000)),
        source=str(res.get("source", "POSTGRESQL")),
    )

    if intel.get("kpis"):
        k_cols = st.columns(len(intel["kpis"]))
        for kc, kpi in zip(k_cols, intel["kpis"]):
            kc.metric(kpi["label"], kpi["value"])

    with st.container(border=True):
        st.markdown("**🧠 Veriye Dayalı Türkçe Yorum**")
        for line in intel.get("summary_lines", []):
            st.markdown(f"- {line}")
        for warn in intel.get("warnings", []):
            st.warning(warn)

    chart_opts = ["auto", "bar", "line", "pie", "scatter", "table"]
    chart_labels = {
        "auto": f"Otomatik ({intel['recommended_chart'].upper()})",
        "bar": "Çubuk (Bar)",
        "line": "Çizgi (Trend)",
        "pie": "Pasta (Pie)",
        "scatter": "Dağılım (Scatter)",
        "table": "Yalnızca Tablo",
    }
    picked_chart = st.selectbox("Grafik Türü", chart_opts, format_func=lambda x: chart_labels[x], key="report_chart_type")
    fig = result_intel.build_plotly_figure(df, chart_type=picked_chart, title=st.session_state.last_question or "")
    if fig is not None:
        st.plotly_chart(fig, width="stretch", key=f"report_plotly_{picked_chart}")

    st.dataframe(df, width="stretch", hide_index=True)

    c1, c2, c3 = st.columns(3)
    c1.download_button(
        "📥 CSV İndir",
        data=df.to_csv(index=False).encode("utf-8-sig"),
        file_name="trsql_sonuc.csv",
        mime="text/csv",
        width="stretch",
    )
    pdf_bytes = result_intel.export_pdf_report(
        st.session_state.last_question or "Sorgu Sonucu",
        df,
        st.session_state.last_sql or "",
        intel,
        schema_name=schema_name,
    )
    c2.download_button(
        "📄 PDF Rapor İndir",
        data=pdf_bytes,
        file_name="trsql_rapor.pdf",
        mime="application/pdf",
        width="stretch",
    )
    c3.download_button(
        "🧾 SQL İndir",
        data=(st.session_state.last_sql or "").encode("utf-8"),
        file_name="trsql_sorgu.sql",
        mime="text/plain",
        width="stretch",
    )


def benchmark_lab() -> None:
    _page_header("15", "Benchmark ve 100 Sorgu Test Lab (L8–L9)", "40 Gold SQL, yerel kanıt raporları ve Q001–Q100 senaryo kayıt defteri.")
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
            width="stretch",
            hide_index=True,
        )
    with t2:
        st.dataframe(
            pd.DataFrame([{"ID": c["id"], "Kategori": c["category"], "Soru": c["question"], "Sıralı": c["ordered"]} for c in cases.cases()]),
            width="stretch",
            hide_index=True,
        )


def system_status() -> None:
    _page_header("16", "Sistem Durumu", "Çalışma sözleşmesi, servis bağlantıları, geri bildirim ve oturum yönetimi.")
    dsn = _active_dsn()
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
        {"Parametre": "MeMo LoRA Adapter", "Değer": "Hazır (Önbellekli)" if mem["adapter_ready"] else "Eğitilmedi"},
        {"Parametre": "Geri Bildirim Havuzu", "Değer": f"{fb['total']} kayıt (👍 {fb['correct']} · 👎 {fb['incorrect']})"},
        {"Parametre": "Sorgu Güvenlik Kapısı", "Değer": "SQLGlot + SQLite mode=ro + Tam Manuel Onay"},
    ]))
    if st.button("Oturumu Sıfırla"):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        init_state()
        st.rerun()


PAGES: dict[str, Callable[[], None]] = {
    "01 · Genel Bakış": overview,
    "02 · Veri Kaynakları": data_sources,
    "03 · Dosya Keşfi": file_discovery,
    "04 · Veri Önizleme": data_preview,
    "05 · Veri Temizleme": data_cleaning,
    "06 · Şema Eşleme": schema_mapping,
    "07 · Tablo İlişkileri": table_relations,
    "08 · PostgreSQL Veri Merkezi": postgres_hub,
    "09 · Knowledge Dataset Factory": knowledge_factory_page,
    "10 · RAG Bilgi Merkezi": rag_center,
    "11 · MeMo ve Context Builder 2.0": memo_and_cb2,
    "12 · Türkçe Sorgu Laboratuvarı": query_lab,
    "13 · Sorgu Akışı (L0–L9)": query_flow,
    "14 · Analiz ve Raporlar": analysis_reports,
    "15 · Benchmark ve 100 Sorgu Test Lab": benchmark_lab,
    "16 · Sistem Durumu": system_status,
}
