"""06 · Şema Eşleme sayfası."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from sqldene import calisma_zamani as runtime
from sqldene.veri_yukleme import esleyici as mapper, yukleyici as loader
from ui.state import active_dsn, go, page_header


def schema_mapping() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    active_cat = runtime.live_catalog(dsn=active_dsn(), schema=active_schema)
    staged = st.session_state.get("staged_import")
    has_staged = bool(staged and staged.get("tables"))
    target_schema = staged["schema"] if has_staged else active_schema

    page_header("06", "Şema Eşleme", f"`{target_schema}` şeması veya yüklenen dosyalar için düzenlenebilir kaynak sütun → PostgreSQL tip eşlemesi.")
    if has_staged and staged is not None:
        st.info(f"`{target_schema}` için hazırlanan veri aktarımı aktif. Tip ve PK seçimleri `02` ve `07` adımlarına aktarılır.")
        existing_overrides = staged.get("type_overrides") or {}
        existing_pk_overrides = staged.get("pk_overrides")
    else:
        st.caption(f"`{target_schema}` canlı şeması veya seçili dosyalar için önizleme.")
        existing_overrides = (st.session_state.get("schema_type_overrides") or {}).get(target_schema, {})
        existing_pk_overrides = None

    rows = mapper.dynamic_mappings(
        files=st.session_state.get("files"), target_schema=target_schema,
        catalog_data=active_cat, staged_tables=(staged or {}).get("tables"),
        type_overrides=existing_overrides, pk_overrides=existing_pk_overrides,
    )
    type_options = list(dict.fromkeys(list(loader.ALLOWED_PG_TYPES) + [r["type"] for r in rows]))
    disabled_cols = ["source", "target", "role"] if has_staged else ["source", "target", "role", "pk"]
    edited_df = st.data_editor(
        pd.DataFrame(rows), disabled=disabled_cols,
        column_config={
            "source": st.column_config.TextColumn("Kaynak Sütun"),
            "target": st.column_config.TextColumn("Hedef Sütun"),
            "type": st.column_config.SelectboxColumn("PostgreSQL Tipi", options=type_options, required=True),
            "pk": st.column_config.CheckboxColumn("PK"),
            "role": st.column_config.TextColumn("Rol"),
        },
        width="stretch", hide_index=True, key=f"schema_mapping_editor_{target_schema}",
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
                    if pk_cols and (df_t[pk_cols].isna().any().any() or df_t.duplicated(subset=pk_cols).any()):
                        pk_warnings.append(f"`{tname}({', '.join(pk_cols)})` anahtarında NULL veya tekrarlayan satır var.")
        return overrides, pk_warnings

    b1, b2, b3 = st.columns(3)
    if b1.button("💾 Tip ve PK Eşlemelerini Kaydet", key="save_schema_mapping_btn"):
        saved, warns = _save_overrides()
        st.success(f"`{target_schema}` için {len(saved)} sütun ayarı kaydedildi.")
        for w in warns:
            st.warning(w)
    if b2.button("🔄 Otomatik Değerlere Sıfırla", key="reset_schema_mapping_btn"):
        st.session_state.get("schema_type_overrides", {}).pop(target_schema, None)
        if has_staged and staged is not None:
            for k in ("type_overrides", "pk_overrides", "approved_fks"):
                staged.pop(k, None)
            staged["detected_fks"] = loader.detect_foreign_keys(staged["tables"])
        st.rerun()
    if b3.button("Eşlemeleri Onayla →", type="primary", key="confirm_schema_mapping_btn"):
        _save_overrides()
        st.session_state.mapped = True
        go("07 · Tablo İlişkileri")
    if has_staged and st.button("📥 Veri Aktarımına Dön (PostgreSQL'e Yükle)", key="back_to_staged_import_btn"):
        _save_overrides()
        go("02 · Veri Kaynakları")
