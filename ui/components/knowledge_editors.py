"""Özel şema bilgi profili editör sekmeleri (`09 · Knowledge Dataset Factory`)."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from sqldene import bilgi_tabani as knowledge, calisma_zamani as runtime, profiller as profiles, rag_motoru as rag


def render_custom_profile_tabs(active_schema: str, cat: dict[str, Any], prof: dict[str, Any]) -> None:
    """Özel şema profilindeki sözlük, kavram, kural, few-shot ve KPI yönetim sekmelerini çizer."""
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
        _tab_descriptions(active_schema, cat, prof)
    with p_tab2:
        _tab_synonyms(active_schema, cat, user_syns, dyn_syns)
    with p_tab3:
        _tab_rules(active_schema, rules_list)
    with p_tab4:
        _tab_few_shots(active_schema, cat, shots_list)
    with p_tab5:
        _tab_kpis(active_schema, cat, kpis_list)

    with st.expander("🔍 Canlı RAG-01/02/04 Doğrulama (Yeniden Başlatma Gerektirmez)", expanded=False):
        st.caption("Bu profilde yaptığınız tüm değişiklikler yeniden başlatmaya gerek kalmadan RAG motoru tarafından anında kullanılır.")
        test_q = st.text_input("Test Sorusu", placeholder="Örn: Eklediğiniz kavram veya iş kuralını tetikleyen bir Türkçe soru yazın", key=f"kf_live_rag_q_{active_schema}")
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
                st.json([{"table": c.get("table"), "column": c.get("column"), "desc": c.get("description")} for c in rag_res.get("relevant_columns", [])[:5]])
                st.markdown("**RAG-04 Seçilen Few-Shot Örnekleri**")
                st.json(rag_res.get("few_shot_examples", []))


def _tab_descriptions(active_schema: str, cat: dict[str, Any], prof: dict[str, Any]) -> None:
    t_rows = [{"Tablo": t, "Açıklama": desc} for t, desc in prof.get("table_descriptions", {}).items()]
    if t_rows:
        st.markdown("**Tablo Açıklamaları**")
        ed_t_df = st.data_editor(pd.DataFrame(t_rows), disabled=["Tablo"], width="stretch", hide_index=True, key=f"kf_tdesc_editor_{active_schema}")
        if st.button("💾 Tablo Açıklamalarını Kaydet", key=f"kf_save_tdesc_{active_schema}"):
            upd_t = profiles.update_table_descriptions(active_schema, ed_t_df.to_dict("records"))
            st.success(f"{upd_t['updated']} tablo açıklaması güncellendi.")
            st.rerun()
    st.markdown("**Sütun Açıklamaları**")
    rows = [{"Tablo": t, "Sütun": c, "Açıklama": desc} for t, cols in prof.get("column_descriptions", {}).items() for c, desc in cols.items()]
    if not rows:
        st.info("Bu şemada düzenlenecek sütun bulunamadı.")
        return
    edited_df = st.data_editor(pd.DataFrame(rows), disabled=["Tablo", "Sütun"], width="stretch", hide_index=True, key=f"kf_desc_editor_{active_schema}")
    d_c1, d_c2 = st.columns(2)
    if d_c1.button("💾 Sütun Açıklamalarını Kaydet", type="primary", key=f"kf_save_desc_{active_schema}", width="stretch"):
        upd = profiles.update_column_descriptions(active_schema, edited_df.to_dict("records"))
        st.success(f"{upd['updated']} sütun açıklaması güncellendi.")
        st.rerun()
    if d_c2.button("🔄 Otomatik Açıklamalara Sıfırla", key=f"kf_reset_desc_{active_schema}", width="stretch"):
        profiles.reset_schema_descriptions(active_schema, cat)
        st.success("Şema açıklamaları katalogdan otomatik olarak sıfırlandı.")
        st.rerun()


def _tab_synonyms(active_schema: str, cat: dict[str, Any], user_syns: list[dict[str, Any]], dyn_syns: list[dict[str, Any]]) -> None:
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
    for idx, syn in enumerate(user_syns):
        r1, r2, r3 = st.columns([3, 3, 1])
        r1.markdown(f"**{syn.get('phrase', '')}**")
        r2.code(syn.get("target", ""), language="text")
        if r3.button("🗑️ Sil", key=f"del_syn_{active_schema}_{idx}", width="stretch"):
            profiles.delete_profile_synonym(active_schema, syn.get("phrase", ""), syn.get("target", ""))
            st.rerun()
    with st.expander(f"Otomatik + Özel Tüm RAG-01 Kavramları ({len(dyn_syns)})", expanded=False):
        st.dataframe(pd.DataFrame(dyn_syns), width="stretch", hide_index=True)


def _tab_rules(active_schema: str, rules_list: list[dict[str, Any]]) -> None:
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


def _tab_few_shots(active_schema: str, cat: dict[str, Any], shots_list: list[dict[str, Any]]) -> None:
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
                fs_res = profiles.add_profile_few_shot(active_schema, fs_q, fs_sql, tables=val.get("tables", []))
                if fs_res.get("saved"):
                    st.success(f"Few-Shot kaydedildi: {fs_res['record']['id']}")
                    st.rerun()
                else:
                    st.warning(fs_res.get("reason", "Kaydedilemedi."))
    st.subheader(f"Kayıtlı Few-Shot Örnekleri ({len(shots_list)})")
    if not shots_list:
        st.caption("Kayıtlı few-shot yok.")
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


def _tab_kpis(active_schema: str, cat: dict[str, Any], kpis_list: list[dict[str, Any]]) -> None:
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
                active_schema, name=k_name, synonyms=k_syns, description=k_desc,
                formula=k_formula, tables=k_tables, columns=k_cols,
                mandatory_filters=k_flt, unit=k_unit, approved=k_app, catalog_data=cat,
            )
            if k_res.get("saved"):
                st.success(f"KPI kaydedildi: {k_res['record']['id']} — {k_res['record']['name']}")
                st.rerun()
            else:
                st.error(k_res.get("reason", "KPI kaydedilemedi."))
    st.subheader(f"Tanımlı Semantik KPI'lar ({len(kpis_list)})")
    if not kpis_list:
        st.caption("Henüz tanımlı KPI yok.")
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
