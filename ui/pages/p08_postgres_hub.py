"""08 · PostgreSQL Veri Merkezi sayfası."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from sqldene import calisma_zamani as runtime, profiller as profiles, sorgu_orkestratoru as orkestrator, veri_setleri as datasets
from sqldene.veri_yukleme import yukleyici as loader
from ui.state import active_dsn, page_header


def postgres_hub() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    dsn = active_dsn()
    page_header("08", "PostgreSQL Veri Merkezi", f"Aktif şema (`{active_schema}`) canlı tablo ve kayıt gezgini.")

    with st.expander("🔌 Dış PostgreSQL Bağlantısı (DSN)", expanded=bool(dsn)):
        st.caption("Kendi PostgreSQL veritabanınıza bağlanmak için DSN girin. Boş bırakılırsa yerel Docker PG kullanılır.")
        dsn_val = st.text_input("PostgreSQL Bağlantı Adresi (DSN)", value=dsn or "", placeholder="postgresql://kullanici:sifre@host:5432/veritabani", key="hub_dsn_input")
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
        res = orkestrator.tablo_onizle(active_schema, tab_name, limit=30, dsn=dsn, catalog_data=cat)
        if res.get("rows"):
            st.dataframe(pd.DataFrame(res["rows"], columns=res["columns"]), width="stretch", hide_index=True)
        else:
            st.info(f"`{active_schema}.{tab_name}` tablosunda kayıt yok.")
    elif not dsn and tab_name in runtime.DEMO_FIXTURE:
        st.dataframe(pd.DataFrame(runtime.DEMO_FIXTURE[tab_name][:20]), width="stretch", hide_index=True)
    else:
        st.warning("Canlı PostgreSQL bağlantısı kapalı.")

    st.divider()
    with st.expander("🗂️ Veri Seti Yöneticisi (F02) ve Veri Setleri Arası İlişkiler", expanded=False):
        ds_items = datasets.list_datasets(dsn=dsn)
        st.dataframe(pd.DataFrame([
            {"Şema": d["schema"], "Görünen Ad": d["display_name"], "Açıklama": d["description"], "Profil": "Hazır" if d["profile_ready"] else "Yok", "MeMo (Deneysel)": "Hazır" if d["memo_ready"] else "Devre dışı"}
            for d in ds_items
        ]), width="stretch", hide_index=True)
        m_c1, m_c2 = st.columns(2)
        with m_c1:
            with st.form("ds_meta_form"):
                cur_meta = next((d for d in ds_items if d["schema"] == active_schema), {})
                new_dname = st.text_input("Görünen Ad", value=cur_meta.get("display_name", active_schema))
                new_ddesc = st.text_input("Açıklama", value=cur_meta.get("description", ""))
                if st.form_submit_button("Bilgileri Kaydet"):
                    datasets.register_dataset(active_schema, display_name=new_dname, description=new_ddesc)
                    st.success("Veri seti bilgileri kaydedildi.")
                    st.rerun()
        with m_c2:
            if st.button("🔄 Şemayı Yeniden Keşfet", key="rediscover_schema_btn", width="stretch"):
                fresh = runtime.live_catalog(dsn=dsn, schema=active_schema)
                if active_schema != "lab":
                    profiles.ensure_profile_from_catalog(active_schema, fresh)
                st.success(f"`{active_schema}` yeniden keşfedildi: {len(fresh.get('tables', {}))} tablo.")
            if active_schema != "lab":
                drop_pg = st.checkbox("PostgreSQL şemasını da kalıcı sil (DROP SCHEMA)", value=False, key="drop_pg_chk")
                if st.button(f"🗑️ `{active_schema}` Veri Setini Sil", key="del_ds_btn", width="stretch"):
                    if datasets.delete_dataset(active_schema, drop_pg_schema=drop_pg, dsn=dsn).get("deleted"):
                        st.session_state.pending_schema = "lab"
                        st.success(f"`{active_schema}` silindi.")
                        st.rerun()
        st.markdown("**Veri Setleri Arası Açık İlişkiler**")
        for xr in datasets.list_cross_dataset_relations():
            xc1, xc2 = st.columns([5, 1])
            xc1.markdown(f"`{xr['id']}` · `{xr['from_schema']}.{xr['from_table']}.{xr['from_column']}` → `{xr['to_schema']}.{xr['to_table']}.{xr['to_column']}`")
            if xc2.button("Sil", key=f"del_xr_{xr['id']}"):
                datasets.delete_cross_dataset_relation(xr["id"])
                st.rerun()
        with st.form("add_xref_form"):
            schemas_avail = [d["schema"] for d in ds_items] or [active_schema]
            x1, x2, x3 = st.columns(3)
            f_sc, f_tb, f_cl = x1.selectbox("Kaynak Şema", schemas_avail, key="xr_f_sc"), x2.text_input("Kaynak Tablo", placeholder="employees"), x3.text_input("Kaynak Sütun", placeholder="city")
            y1, y2, y3 = st.columns(3)
            t_sc, t_tb, t_cl = y1.selectbox("Hedef Şema", schemas_avail, key="xr_t_sc"), y2.text_input("Hedef Tablo", placeholder="customers"), y3.text_input("Hedef Sütun", placeholder="city")
            x_note = st.text_input("Açıklama (Opsiyonel)")
            if st.form_submit_button("İlişkiyi Tanımla") and f_tb.strip() and f_cl.strip() and t_tb.strip() and t_cl.strip():
                datasets.add_cross_dataset_relation(f_sc, f_tb, f_cl, t_sc, t_tb, t_cl, note=x_note)
                st.success("Veri setleri arası ilişki kaydedildi.")
                st.rerun()
