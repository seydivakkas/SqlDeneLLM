"""Streamlit oturum durumu (session_state), izolasyon ve ortak gezinme yardımcıları."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import streamlit as st

from sqldene import calisma_zamani as runtime, yapilandirma as config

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
            "11 · İş Kuralları ve Context Builder 2.0",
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
        "pending_hazirlik": None,
        "pending_sorgu_id": None,
        "pending_onay_parmak_izi": None,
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
            "pending_sql", "pending_ctx", "pending_gate", "pending_hazirlik",
            "pending_sorgu_id", "pending_onay_parmak_izi", "pending_clarification",
            "last_result", "last_sql", "last_question", "sql_explanation",
        ):
            state[key] = None
        state["conversation_turns"] = []
        state["last_resolved_question"] = ""
        state["report_chart_type"] = "auto"
        return {"scope_reset": True, "model_reset": False}

    if model_changed:
        for key in (
            "pending_sql", "pending_ctx", "pending_gate", "pending_hazirlik",
            "pending_sorgu_id", "pending_onay_parmak_izi", "sql_explanation",
        ):
            state[key] = None
        return {"scope_reset": False, "model_reset": True}

    return {"scope_reset": False, "model_reset": False}


def turkce_durum_etiketi(status: str | None) -> str:
    """Eski veya yeni sorgu durum kodunu Türkçe okunabilir etikete dönüştürür."""
    from sqldene import durum_makinesi as dm

    durum = dm.turkce_duruma_cevir(status)
    return f"{durum.value} — {dm.durum_aciklamasi(durum)}"


def active_dsn() -> str | None:
    dsn = str(st.session_state.get("active_dsn", "") or "").strip()
    return dsn or None


def progress_count() -> int:
    flags = ["selected", "scanned", "cleaned", "mapped", "related", "imported"]
    return sum(1 for f in flags if st.session_state.get(f))


def go(page_name: str) -> None:
    """Sol menü widget'ıyla çakışmadan güvenli sayfa geçişi yapar."""
    st.session_state.pending_page = page_name
    st.rerun()


def page_header(code: str, title: str, subtitle: str) -> None:
    st.markdown(f'<div class="trsql-eyebrow">TRSQL STUDIO / {code}</div>', unsafe_allow_html=True)
    st.title(title)
    st.caption(subtitle)


def active_modes() -> list[str]:
    return ["E0", "E1", "E2"] if config.is_experimental_memo_enabled() else ["E0", "E1"]


def memo_used(ctx: dict[str, Any] | None) -> bool:
    return bool(ctx) and any(str(r).startswith("[MeMo") for r in ctx.get("business_rules", []))


def hazirlik_to_ui(haz: dict[str, Any]) -> dict[str, Any]:
    """Merkezi `sorgu_hazirla` çıktısını UI bileşenlerinin beklediği alanlarla hizalar."""
    return {
        "status": haz.get("eski_durum") or haz.get("durum", "ERROR"),
        "durum": haz.get("durum", ""),
        "durum_aciklamasi": haz.get("durum_aciklamasi", ""),
        "sorgu_id": haz.get("sorgu_id", ""),
        "onay_parmak_izi": haz.get("onay_parmak_izi"),
        "sql": haz.get("uretilen_sql") or None,
        "context": haz.get("baglam"),
        "validation": haz.get("dogrulama_sonucu"),
        "router": haz.get("router"),
        "reason": haz.get("hata", ""),
        "hazirlik": haz,
    }


def push_history(
    question: str,
    mode: str,
    sql: str | None,
    status: str,
    row_count: int | None = None,
) -> None:
    """Oturum sorgu geçmişine yeni bir kayıt ekler (en yeni üstte, en fazla 25 kayıt)."""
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
