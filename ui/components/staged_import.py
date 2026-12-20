"""Ön incelemeli veri yükleme (`staged_import`) ve manuel FK düzenleyici bileşenleri."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from sqldene import calisma_zamani as runtime, profiller as profiles, veri_setleri as datasets
from sqldene.veri_yukleme import yukleyici as loader
from ui.state import active_dsn, go


def render_staged_import_preview(staged: dict[str, Any]) -> None:
    """Keşfedilen tablolar, FK onayı ve PostgreSQL aktarım düğmesi."""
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
        col_types = ", ".join(f"{c} ({staged_overrides.get(f'{tname}.{c}') or loader.infer_pg_type(df[c])})" for c in list(df.columns)[:5])
        if len(df.columns) > 5:
            col_types += f" ... (+{len(df.columns) - 5})"
        tbl_summary.append({"Tablo": tname, "Satır": len(df), "Sütun": len(df.columns), "PK Adayı": ", ".join(pk_cols) if pk_cols else "—", "Örnek Tipler": col_types})
    st.dataframe(pd.DataFrame(tbl_summary), width="stretch", hide_index=True)
    if staged_overrides or staged_pks:
        st.caption(f"Özel şema tercihleri aktif: {len(staged_overrides)} sütun tipi, {len(staged_pks)} tablo PK ayarı.")
    sc1, sc2 = st.columns(2)
    if sc1.button("🛠️ Sütun Tipleri & PK Düzenle (06 · Şema Eşleme)", key="edit_staged_types_btn"):
        go("06 · Şema Eşleme")
    if sc2.button("🔗 İlişkileri Doğrula / Düzenle (07 · Tablo İlişkileri)", key="edit_staged_fks_btn"):
        go("07 · Tablo İlişkileri")

    all_fks, approved_set, has_approved_key = _merge_staged_fks(staged)
    approved_fks: list[dict[str, str]] = []
    if all_fks:
        st.markdown("**Olası Tablo İlişkileri (Kullanıcı Onayı)**")
        fk_df = pd.DataFrame([
            {
                "Onayla": ((fk["from_table"], fk["from_column"], fk["to_table"], fk["to_column"]) in approved_set if has_approved_key else True),
                "Kaynak": f"{fk['from_table']}.{fk['from_column']}",
                "Hedef": f"{fk['to_table']}.{fk['to_column']}",
            }
            for fk in all_fks
        ])
        edited_fks = st.data_editor(fk_df, disabled=["Kaynak", "Hedef"], width="stretch", hide_index=True, key="staged_fk_editor")
        for row, raw_fk in zip(edited_fks.to_dict("records"), all_fks):
            if row.get("Onayla"):
                approved_fks.append(raw_fk)
    else:
        st.caption("Otomatik FK ilişkisi tespit edilmedi; tablolar bağımsız olarak yüklenecek.")

    post_load_target = st.radio(
        "Yükleme sonrası açılacak ekran",
        ["09 · Knowledge Dataset Factory (Sözlük & Kuralları Düzenle)", "12 · Türkçe Sorgu Laboratuvarı"],
        horizontal=True,
        key="post_load_target",
    )
    if st.button("✅ Onaylı Tablo ve İlişkileri PostgreSQL'e Yükle →", type="primary", key="commit_staged_pg"):
        try:
            res = loader.load_dataframes_to_postgres(
                staged["schema"], staged["tables"], dsn=active_dsn(),
                approved_fks=approved_fks, column_type_overrides=staged.get("type_overrides"),
                pk_overrides=staged.get("pk_overrides"),
            )
            datasets.register_dataset(res["schema"], display_name=staged.get("display_name", res["schema"]))
            new_cat = runtime.live_catalog(dsn=active_dsn(), schema=res["schema"])
            draft_prof = profiles.ensure_profile_from_catalog(res["schema"], new_cat)
            st.session_state.get("schema_type_overrides", {}).pop(staged["schema"], None)
            st.session_state.pop("staged_import", None)
            st.success(
                f"`{res['schema']}` şeması PostgreSQL'de oluşturuldu! "
                f"({len(res['tables'])} tablo, {len(res['foreign_keys'])} onaylı FK, "
                f"{len(draft_prof.get('business_rules', []))} taslak iş kuralı, "
                f"{len(draft_prof.get('few_shots', []))} few-shot örneği)"
            )
            st.session_state.pending_schema = res["schema"]
            st.session_state.pending_sql = None
            st.session_state.pending_ctx = None
            st.session_state.question = f"{res['schema']} şemasındaki kayıt özetini göster."
            go("09 · Knowledge Dataset Factory" if post_load_target.startswith("09") else "12 · Türkçe Sorgu Laboratuvarı")
        except (OSError, ValueError, RuntimeError) as exc:
            st.error(f"PostgreSQL yükleme hatası: {exc}")


def render_staged_fk_editor(staged: dict[str, Any]) -> None:
    """`07 · Tablo İlişkileri` sayfasındaki onay ve manuel tekil/bileşik FK ekleme paneli."""
    st.divider()
    st.subheader("İlişki Onayı ve Manuel FK Ekleme (`staged_import`)")
    all_fks, approved_set, has_approved_key = _merge_staged_fks(staged)
    edited_approved: list[dict[str, Any]] = []
    if all_fks:
        fk_df = pd.DataFrame([
            {
                "Onayla": ((fk["from_table"], fk["from_column"], fk["to_table"], fk["to_column"]) in approved_set if has_approved_key else True),
                "Kaynak": f"{fk['from_table']}.{fk['from_column']}",
                "Hedef": f"{fk['to_table']}.{fk['to_column']}",
            }
            for fk in all_fks
        ])
        edited_fk_df = st.data_editor(fk_df, disabled=["Kaynak", "Hedef"], width="stretch", hide_index=True, key=f"rel_staged_fk_editor_{staged['schema']}")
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
            from_cols_sel = mc2.multiselect("Kaynak Sütun(lar)", list(staged["tables"][from_tbl].columns), key="manual_fk_from_cols")
            to_tbl_opts = [t for t in table_names if t != from_tbl] or table_names
            to_tbl = mc3.selectbox("Hedef Tablo", to_tbl_opts, key="manual_fk_to_tbl")
            to_cols_sel = mc4.multiselect("Hedef Sütun(lar)", list(staged["tables"][to_tbl].columns), key="manual_fk_to_cols")
            if st.button("FK Ekle", key="add_manual_fk_btn"):
                if not from_cols_sel or not to_cols_sel:
                    st.warning("En az bir kaynak ve bir hedef sütun seçin.")
                elif len(from_cols_sel) != len(to_cols_sel):
                    st.warning("Bileşik FK için seçilen kaynak ve hedef sütun sayıları eşit olmalıdır.")
                else:
                    new_fk: dict[str, Any] = {
                        "from_table": from_tbl, "from_column": ", ".join(from_cols_sel),
                        "to_table": to_tbl, "to_column": ", ".join(to_cols_sel),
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
    if rb1.button("💾 Onaylı FK'ları Kaydet", key="save_rel_fks_btn"):
        staged["approved_fks"] = edited_approved
        st.success(f"{len(edited_approved)} FK ilişkisi kaydedildi.")
        st.rerun()
    if rb2.button("📥 Veri Aktarımına Dön (PostgreSQL'e Yükle)", type="primary", key="rel_back_import_btn"):
        staged["approved_fks"] = edited_approved
        st.session_state.related = True
        go("02 · Veri Kaynakları")


def _merge_staged_fks(staged: dict[str, Any]) -> tuple[list[dict[str, Any]], set[tuple[str, str, str, str]], bool]:
    det_fks = staged.get("detected_fks", [])
    has_approved_key = "approved_fks" in staged
    approved_list = staged.get("approved_fks") or []
    approved_set = {(fk["from_table"], fk["from_column"], fk["to_table"], fk["to_column"]) for fk in approved_list}
    all_fks: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str, str]] = set()
    for fk in list(det_fks) + list(approved_list):
        k = (fk["from_table"], fk["from_column"], fk["to_table"], fk["to_column"])
        if k not in seen:
            seen.add(k)
            all_fks.append(fk)
    return all_fks, approved_set, has_approved_key
