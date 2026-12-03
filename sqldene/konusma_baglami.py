"""Bağlamı Koruyan Takip Soruları Yöneticisi (06): Son 3 başarılı turu yönetir ve takip sorularını netleştirir."""

from __future__ import annotations

import json
import re
import urllib.request
from typing import Any

from sqldene import bilgi_tabani as knowledge

MAX_TURNS = 3

_FOLLOWUP_MARKERS = (
    "sadece", "yalnizca", "bunlardan", "bunlarin", "onlarin", "onlari",
    "bunun", "peki", "ayrica", "haric", "disinda", "yerine", "icinde",
    "sirala", "grupla", "azalan", "artan", "ilk ", "son ", "en fazla", "en az",
)


_ANAPHORA_MARKERS = (
    "bunlardan", "bunlarin", "bunlari", "onlarin", "onlari", "bunun", "onun",
    "peki", "ayrica", "yerine", "ayni",
)
_RESTRICTION_STARTERS = ("sadece", "yalnizca", "haric", "disinda")


def _has_own_entity(question: str, catalog_data: dict[str, Any] | None) -> bool:
    """Soru, aktif katalogdaki bir tabloyu/sütunu kendi başına adlandırıyor mu (RAG-01 eşlemesiyle)?

    Değer eşleşmeleri (ör. "İstanbul") sayılmaz; "Sadece İstanbul" hâlâ bir takip sorusudur.
    """
    if not catalog_data or not catalog_data.get("tables"):
        return False
    try:
        items = knowledge.dynamic_synonyms_for_catalog(catalog_data, extra_synonyms=catalog_data.get("synonyms"))
        links = knowledge.query_links(question, items=items)
    except Exception:
        return False
    tables = {str(t).lower() for t in catalog_data["tables"]}
    date_cols: dict[str, set[str]] = {}
    for t, tinfo in catalog_data["tables"].items():
        for c, cinfo in (tinfo.get("columns") or {}).items():
            if any(k in str(cinfo.get("type", "")).upper() for k in ("DATE", "TIME")):
                date_cols.setdefault(str(t).lower(), set()).add(str(c).lower())
    for lnk in links:
        # Yalnızca varlık/ölçüt eşleşmeleri sayılır; değer, tarih, filtre ve SQL kalıbı eşleşmeleri
        # ("İstanbul", "2026 yılı", "tamamlanan") tek başına bağımsız bir soru oluşturmaz.
        if lnk.get("type") not in {"table", "column", "metric"}:
            continue
        tgt = str(lnk.get("target", "")).strip().lower()
        if tgt in tables:
            return True
        if re.fullmatch(r"[\w.]+\.\w+", tgt) and tgt.rsplit(".", 1)[0] in tables:
            t_key, c_key = tgt.rsplit(".", 1)
            if c_key in date_cols.get(t_key, set()):
                continue  # "ay", "yıl" → order_date: dönem filtresidir, yeni bir varlık değil
            return True
    return False


def is_followup_question(
    question: str,
    turns: list[dict[str, Any]],
    catalog_data: dict[str, Any] | None = None,
) -> bool:
    """Yeni sorunun önceki turlara dayalı bir takip sorusu olup olmadığını belirler.

    `catalog_data` verilirse: kendi tablosunu/sütununu adlandıran ("Ürünlere göre ciroyu azalan
    sırada göster") sorular, "azalan/ilk/son" gibi sıralama kelimeleri içerse bile bağımsız
    sayılır; yalnızca zamir/atıf ("bunların", "peki") ya da başta kısıtlayıcı ("sadece ...")
    varsa takip sorusudur. Katalog verilmezse eski davranış korunur.
    """
    if not turns or not question or not question.strip():
        return False
    q_norm = knowledge.normalized(question)
    if not q_norm:
        return False

    words = q_norm.split()
    if any(w in words for w in _ANAPHORA_MARKERS):
        return True

    if catalog_data is not None and _has_own_entity(question, catalog_data):
        return words[0] in _RESTRICTION_STARTERS

    for marker in _FOLLOWUP_MARKERS:
        if q_norm.startswith(marker.strip()) or f" {marker.strip()} " in f" {q_norm} ":
            return True

    # Çok kısa filtreleme/ekleme ifadeleri (ör. "İstanbul için", "2026 yılı")
    if len(words) <= 4 and not any(w in q_norm for w in ("kim", "nedir", "kac", "listele", "goster", "hesapla")):
        return True
    return False


def _needs_llm_rewrite(question: str) -> bool:
    q_norm = knowledge.normalized(question)
    pronoun_markers = ("bunlar", "onlar", "bunun", "onun", "peki", "ayni", "burada", "oradan")
    return any(p in q_norm for p in pronoun_markers)


def resolve_followup(
    question: str,
    turns: list[dict[str, Any]],
    model: str | None = None,
    ollama_url: str | None = None,
    catalog_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Takip sorusunu önceki bağlamla birleştirir; yalnızca karmaşık/zamirli sorularda LLM rewrite uygular."""
    if not is_followup_question(question, turns, catalog_data=catalog_data):
        return {
            "is_followup": False,
            "resolved_question": question.strip(),
            "rewritten_by_llm": False,
        }

    last = turns[-1]
    prev_q = last.get("resolved_question") or last.get("original_question") or ""
    deterministic = f"{prev_q.rstrip('?.! ')} — Takip koşulu: {question.strip()}"

    if _needs_llm_rewrite(question) and model and ollama_url:
        prompt = (
            "Aşağıdaki konuşma bağlamına göre son kullanıcı takip sorusunu tek başına anlaşılır, "
            "eksiksiz bir Türkçe veri sorgusu cümlesine dönüştür. Sadece tek cümle yaz.\n\n"
            f"Önceki Soru: {prev_q}\n"
            f"Önceki Kullanılan Tablolar: {', '.join(last.get('tables', []))}\n"
            f"Takip Sorusu: {question.strip()}\n\n"
            "Tam Türkçe Soru:"
        )
        try:
            url = ollama_url.rstrip("/") + "/api/generate"
            payload = {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "think": False,
                "options": {"temperature": 0, "num_predict": 120},
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                rewritten = " ".join(str(body.get("response", "")).split()).strip()
                if rewritten and len(rewritten) >= 6:
                    return {
                        "is_followup": True,
                        "resolved_question": rewritten,
                        "rewritten_by_llm": True,
                    }
        except Exception:
            pass

    return {
        "is_followup": True,
        "resolved_question": deterministic,
        "rewritten_by_llm": False,
    }


def make_turn_record(
    original_question: str,
    resolved_question: str,
    sql: str,
    preview_info: dict[str, Any],
    datasets: list[str] | None = None,
    kpis: list[str] | None = None,
) -> dict[str, Any]:
    """Başarılı bir sorgu sonrası konuşma turu özetini (ham sonuç satırı olmadan) oluşturur."""
    return {
        "original_question": original_question.strip(),
        "resolved_question": resolved_question.strip(),
        "sql": sql.strip(),
        "datasets": list(datasets or preview_info.get("datasets", [])),
        "tables": list(preview_info.get("tables", [])),
        "kpis": list(kpis or preview_info.get("kpis", [])),
        "filters": list(preview_info.get("filters", [])),
        "date_ranges": list(preview_info.get("date_ranges", [])),
        "group_by": list(preview_info.get("group_by", [])),
        "order_by": list(preview_info.get("order_by", [])),
    }


def append_turn(turns: list[dict[str, Any]], new_turn: dict[str, Any]) -> list[dict[str, Any]]:
    """En fazla son 3 başarılı konuşma turunu saklar."""
    updated = list(turns) + [new_turn]
    return updated[-MAX_TURNS:]


def format_context_block(turns: list[dict[str, Any]]) -> list[str]:
    """Context Builder 2.0 için son turların ham satırsız özet satırlarını üretir."""
    lines: list[str] = []
    for idx, t in enumerate(turns[-MAX_TURNS:], start=1):
        tbls = ", ".join(t.get("tables", [])) or "—"
        flts = "; ".join(t.get("filters", [])) or "yok"
        lines.append(
            f"Tur {idx}: Soru='{t.get('resolved_question', t.get('original_question', ''))}' | "
            f"Tablolar=[{tbls}] | Filtreler=[{flts}] | SQL={t.get('sql', '')}"
        )
    return lines
