"""14 · Analiz ve Raporlar sayfası."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from sqldene import sonuc_zekasi as result_intel
from ui.state import page_header


def analysis_reports() -> None:
    page_header("14", "Analiz ve Raporlar (F08 · Result Intelligence)", "Dinamik tablo, Plotly grafik, veriye dayalı Türkçe yorum ve CSV / PDF / SQL dışa aktarma.")
    res = st.session_state.last_result
    if not res:
        st.info("Henüz çalıştırılmış bir sorgu sonucu yok. '12 · Türkçe Sorgu Laboratuvarı' üzerinden bir sorguyu onaylayıp çalıştırın.")
        return

    schema_name = st.session_state.get("last_schema") or st.session_state.get("active_schema", "lab")
    df = pd.DataFrame(res["rows"], columns=res["columns"])
    st.subheader(st.session_state.last_question or "Sorgu Sonucu")
    st.caption(f"Şema: `{schema_name}` · Veri kaynağı: {res['source']} · Satır sayısı: {res['row_count']}")

    # Yeni sorgu veya farklı sonuç geldiğinde yapışkan grafik türü seçimini otomatik moda sıfırla
    res_sig = (st.session_state.get("last_sql") or "", res.get("row_count", 0), tuple(res.get("columns", [])))
    if st.session_state.get("_report_result_sig") != res_sig:
        st.session_state["_report_result_sig"] = res_sig
        st.session_state["report_chart_type"] = "auto"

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
    c1.download_button("📥 CSV İndir", data=df.to_csv(index=False).encode("utf-8-sig"), file_name="trsql_sonuc.csv", mime="text/csv", width="stretch")
    pdf_bytes = result_intel.export_pdf_report(st.session_state.last_question or "Sorgu Sonucu", df, st.session_state.last_sql or "", intel, schema_name=schema_name)
    c2.download_button("📄 PDF Rapor İndir", data=pdf_bytes, file_name="trsql_rapor.pdf", mime="application/pdf", width="stretch")
    c3.download_button("🧾 SQL İndir", data=(st.session_state.last_sql or "").encode("utf-8"), file_name="trsql_sorgu.sql", mime="text/plain", width="stretch")
