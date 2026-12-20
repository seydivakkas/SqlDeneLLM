"""11 · İş Kuralları ve Context Builder 2.0 sayfası."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from sqldene import bellek_yonetimi as management, calisma_zamani as runtime, rag_motoru as rag, yapilandirma as config
from ui.state import active_dsn, page_header


def memo_and_cb2() -> None:
    active_schema = st.session_state.get("active_schema", "lab")
    active_cat = runtime.live_catalog(dsn=active_dsn(), schema=active_schema)
    page_header(
        "11",
        "İş Kuralları (Semantik Katman) ve Context Builder 2.0 (L5)",
        f"Aktif Şema: `{active_schema}` · Deterministik iş kuralları, onaylı KPI tanımları ve 5 modüllü Context Builder 2.0.",
    )
    rules = active_cat.get("business_rules") or []
    kpis = active_cat.get("kpis") or []
    memo_enabled = config.is_experimental_memo_enabled()
    status = management.memory_status(schema_name=active_schema)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Onaylı İş Kuralı", len(rules))
    c2.metric("Semantik KPI", len(kpis))
    c3.metric("Aktif Çalışma Yolu", "Deterministik Kural + RAG")
    c4.metric(
        "Deneysel MeMo",
        "Açık (Hazır)" if (memo_enabled and status["adapter_ready"]) else ("Açık (Adapter yok)" if memo_enabled else "Devre dışı"),
    )

    st.subheader(f"📋 Deterministik İş Kuralları & Onaylı KPI Katmanı · `{active_schema}`")
    st.caption(
        "Üretim yolunda iş kuralları ve KPI formülleri eğitilmemiş bir adaptörden değil, "
        "şema profilindeki (JSON/YAML) doğrulanmış deterministik kayıtlardan okunur."
    )
    rule_col, kpi_col = st.columns(2)
    with rule_col:
        st.markdown("**İş Kuralları**")
        if rules:
            st.dataframe(pd.DataFrame([
                {
                    "ID": r.get("id", "—") if isinstance(r, dict) else "—",
                    "Kural": r.get("text", str(r)) if isinstance(r, dict) else str(r),
                    "Durum": r.get("status", "active") if isinstance(r, dict) else "active",
                }
                for r in rules
            ]), width="stretch", hide_index=True)
        else:
            st.info(f"`{active_schema}` şeması için tanımlı iş kuralı bulunamadı.")
    with kpi_col:
        st.markdown("**Semantik KPI Tanımları**")
        if kpis:
            st.dataframe(pd.DataFrame([
                {
                    "ID": k.get("id", "—") if isinstance(k, dict) else "—",
                    "KPI": k.get("name", str(k)) if isinstance(k, dict) else str(k),
                    "Formül": (k.get("formula") or "Tanımsız") if isinstance(k, dict) else "—",
                }
                for k in kpis
            ]), width="stretch", hide_index=True)
        else:
            st.info(f"`{active_schema}` şeması için tanımlı KPI bulunamadı.")

    st.subheader(f"Context Builder 2.0 (5 Modül: builder, formatter, budget, validator, trace) · `{active_schema}`")
    ctx = rag.retrieve(st.session_state.rag_question, live_schema=active_cat, mode="E1")
    st.write("Token Bütçesi:", ctx["token_report"])
    st.dataframe(pd.DataFrame(ctx["cb_trace"]), width="stretch", hide_index=True)

    with st.expander("🧪 Deneysel MeMo Modülü (Varsayılan Kapalı · ENABLE_EXPERIMENTAL_MEMO)", expanded=False):
        if not memo_enabled:
            st.info(
                "MeMo devre dışı (`ENABLE_EXPERIMENTAL_MEMO=false`). Eğitilmiş adapter diskte bulunmadığı ve "
                "doğruluk katkısı henüz ölçülmediği için üretim yolundan ayrılmıştır; "
                "`transformers`/`peft` bağımlılıkları yüklenmez."
            )
        else:
            st.warning("Deneysel MeMo bayrağı açık (`ENABLE_EXPERIMENTAL_MEMO=true`). Adapter hazır değilse ağır CPU yüklemesine girmez.")
            st.dataframe(pd.DataFrame(status.get("requirements_checklist", [])), width="stretch", hide_index=True)
            b1, b2 = st.columns(2)
            if b1.button("Reflection QA (300/60/100) Üret"):
                res = management.run_memory("reflection")
                st.success("Reflection QA dosyaları outputs/ altına yazıldı.") if res["ok"] else st.error(res["stderr"])
            device = b2.selectbox("Eğitim Cihazı", ["cpu", "cuda"])
            if b2.button("MeMo LoRA Eğitimi Başlat"):
                res = management.run_memory("train", device=device, epochs=3)
                st.success("Eğitim tamamlandı.") if res["ok"] else st.warning(res["stderr"] or res["stdout"])
