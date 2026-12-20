"""02 · Veri Kaynakları sayfası."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from sqldene import rag_motoru as rag
from sqldene.veri_yukleme import kesif as discovery, yukleyici as loader
from ui.components.staged_import import render_staged_import_preview
from ui.state import active_dsn, go, page_header


def data_sources() -> None:
    page_header("02", "Veri Kaynakları (F01)", "CSV, Excel (.xlsx), JSON dosyaları veya veri klasörlerinden yeni PostgreSQL şemaları oluşturun.")

    with st.container(border=True):
        st.subheader("📤 Dosya veya Klasörden Ön İncelemeli PostgreSQL Yükleme")
        ds_col1, ds_col2 = st.columns(2)
        target_schema = ds_col1.text_input("Hedef Yeni Şema Adı", value="ozel_veri", key="upload_schema_name")
        display_name = ds_col2.text_input("Veri Seti Görünen Adı", value="", placeholder="Örn: Hastane Klinik Verileri", key="upload_display_name")

        src_mode = st.radio("Kaynak Türü", ["Dosya Yükle (CSV / Excel / JSON)", "Yerel Klasör Yükle"], horizontal=True, key="import_source_mode")
        if src_mode == "Dosya Yükle (CSV / Excel / JSON)":
            uploaded = st.file_uploader("Bir veya daha fazla CSV, TSV, Excel (.xlsx) veya JSON dosyası seçin", type=["csv", "tsv", "xlsx", "json"], accept_multiple_files=True)
            if uploaded and st.button("🔍 Tipleri ve İlişkileri Keşfet (Önizle)", type="primary", key="stage_files_btn"):
                try:
                    dfs: dict[str, pd.DataFrame] = {}
                    for uf in uploaded:
                        parsed = loader.parse_uploaded_tables(uf.name, uf.getvalue())
                        for tname, df in parsed.items():
                            key_name, idx_dup = tname, 2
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
                except (OSError, ValueError, KeyError) as exc:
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
                except (OSError, ValueError, KeyError) as exc:
                    st.error(f"Klasör okuma hatası: {exc}")

        staged = st.session_state.get("staged_import")
        if staged and staged.get("tables"):
            render_staged_import_preview(staged)

    with st.container(border=True):
        st.subheader("🧪 Hazır Örnek İK Veri Seti Üret ve PostgreSQL'e Yükle (`hr_demo`)")
        st.caption("`sample_datasets/ik_demo/` altına gerçek `departments.xlsx`, `employees.csv` ve `leaves.csv` dosyaları üretir ve `hr_demo` şemasına aktarır.")
        if st.button("Örnek İK Veri Setini Üret, Yükle ve Sorgulamaya Geç →", type="primary", key="gen_load_hr"):
            try:
                hr = loader.generate_sample_hr_dataset(rag.ROOT_DIR / "sample_datasets" / "ik_demo")
                res = loader.load_dataframes_to_postgres("hr_demo", hr["tables"], dsn=active_dsn())
                st.success(f"`hr_demo` şeması hazır! Dosyalar: `{hr['dir']}` · {len(res['tables'])} tablo, {len(res['foreign_keys'])} FK.")
                st.session_state.pending_schema = "hr_demo"
                st.session_state.pending_sql = None
                st.session_state.pending_ctx = None
                st.session_state.question = "Departmanlara göre ortalama maaşı azalan sırada göster."
                go("12 · Türkçe Sorgu Laboratuvarı")
            except (OSError, ValueError, RuntimeError) as exc:
                st.error(f"İK veri seti yüklenemedi: {exc}")

    st.divider()
    st.subheader("Klasik L0 Örnek Klasör Akışı (`lab` Satış Veri Seti)")
    folder_path = st.text_input("Yerel Klasör Yolu (opsiyonel)", placeholder=r"C:\Veriler\Sirket_Verileri")
    c1, c2 = st.columns(2)
    if c1.button("Örnek Klasörü Seç (Şirket_Verileri/)"):
        st.session_state.files = discovery.sample_company_files()
        st.session_state.selected = True
        st.session_state.scanned = False
        st.success(f"{len(st.session_state.files)} örnek dosya seçildi.")
    if c2.button("Yerel Klasörü Tara") and folder_path.strip():
        found = discovery.discover_directory(folder_path.strip())
        if found:
            st.session_state.files = found
            st.session_state.selected = True
            st.session_state.scanned = True
            st.success(f"{len(found)} dosya bulundu.")
        else:
            st.warning("Belirtilen klasörde desteklenen dosya bulunamadı.")
    if st.session_state.selected and st.button("Dosyaları Keşfet →"):
        st.session_state.scanned = True
        go("03 · Dosya Keşfi")
