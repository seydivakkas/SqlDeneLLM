"""Sorgu sonucu + geri bildirim döngüsü ve kalıcı sorgu geçmişi/favoriler paneli."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from sqldene import (
    calisma_zamani as runtime,
    geri_bildirim as feedback,
    sonuc_zekasi as result_intel,
    sorgu_gecmisi as query_hist,
)


def render_result_and_feedback(active_schema: str, active_model: str, active_cat: dict[str, Any], mode_code: str) -> None:
    """Sonuç tablosu, Türkçe özet, Plotly grafik ve geri bildirim düğmeleri."""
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


def render_history_and_favorites() -> None:
    """Kalıcı sorgu geçmişi (`outputs/sorgu_gecmisi.jsonl`) ve oturum favorileri."""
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
                    c_info.markdown(f"`{item.get('timestamp', '')}` **{item.get('schema', '')}** · `{item.get('status', '')}`{rows_txt}{dur_txt} — {item.get('question', '')}")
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
