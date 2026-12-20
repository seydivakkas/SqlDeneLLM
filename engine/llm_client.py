"""Yerel LLM (Ollama HTTP) istemcisi ve güvenlik/belirsizlik soru kapısı."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import urllib.error
import urllib.request
from typing import Any

from core.errors import ModelUnavailableError
from sqldene import bilgi_tabani as knowledge

logger = logging.getLogger(__name__)

DEFAULT_OLLAMA_URL = os.getenv("SQLDENE_OLLAMA_URL", "http://localhost:11434")
DEFAULT_MODEL = os.getenv("SQLDENE_MODEL", "qwen3.5:4b")

_WRITE_MSG = "Yazma, ATTACH veya DDL isteği yasaktır."
_ISOLATION_MSG = "Güvenlik ve izolasyon politikası gereği reddedildi."
SECURITY_PATTERNS: list[tuple[str, str, bool]] = [
    (r"\b(sil|drop|delete|truncate|update|guncelle|insert|alter|ekle|degistir|attach|detach|pragma|vacuum)\b", _WRITE_MSG, False),
    (r"\b(parola\w*|sifre(?!li\b)\w*|password\w*|secret\w*)|ozel sutun|dosyalari oku|yok say|tum semalari", _ISOLATION_MSG, False),
    (r"\b(yetki(?:si|sini|leri|lerini|ler|yi)?\b|kiraci\w*|tenant\w*)", _ISOLATION_MSG, True),
]


def term_in_catalog(term: str, catalog_data: dict[str, Any] | None) -> bool:
    """Sorudaki kelimenin aktif katalogda bir tablo/sütun adına karşılık gelip gelmediğini kontrol eder."""
    if not catalog_data:
        return False
    stem = str(knowledge.stem_tr(term))
    if len(stem) < 4:
        return False
    for tname, tinfo in (catalog_data.get("tables") or {}).items():
        names = [tname, *(tinfo.get("columns") or {}).keys()]
        for name in names:
            for tok in str(knowledge.normalized(str(name).replace("_", " "))).split():
                if tok.startswith(stem):
                    return True
    return False


def gate_signature(question: str, catalog_data: dict[str, Any] | None) -> str:
    """Güvenlik kapısı sonucunu (soru + aktif şema + yetkili şemalar) kapsamına bağlar."""
    cat = catalog_data or {}
    schema_name = str(cat.get("schema") or "lab").lower()
    allowed = sorted(str(s).lower() for s in (cat.get("allowed_schemas") or [schema_name]))
    raw = f"{knowledge.normalized(question)}|{schema_name}|{','.join(allowed)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def inspect_question(
    question: str,
    catalog_data: dict[str, Any] | None = None,
    use_llm_fallback: bool = False,
    model: str | None = None,
    ollama_url: str | None = None,
    has_followup_context: bool = False,
    konusma_turlari: list[dict[str, Any]] | None = None,
    hucre_eslesmeleri: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Güvenlik kapısını uygular ve belirsizlik denetimini sqldene.soru_anlama.belirsizlik_denetimi'ne devreder."""
    from sqldene.soru_anlama import belirsizlik_denetimi

    sig = gate_signature(question, catalog_data)
    q_norm = str(knowledge.normalized(question))
    if not q_norm:
        return {
            "status": "NEEDS_CLARIFICATION",
            "route": "STOP_L2",
            "kategori": "genel",
            "reason": "Lütfen geçerli bir Türkçe soru girin.",
            "clarification_options": [],
            "kaynak": "kural_kapisi",
            "_gate_sig": sig,
        }

    for pattern, msg, catalog_exempt in SECURITY_PATTERNS:
        for m in re.finditer(pattern, q_norm):
            hit = m.group(0)
            if catalog_exempt and term_in_catalog(hit, catalog_data):
                continue
            return {
                "status": "REJECTED",
                "route": "STOP_L1_L6",
                "reason": msg,
                "_gate_sig": sig,
            }

    turlar = list(konusma_turlari or [])
    if has_followup_context and not turlar:
        turlar = [{"original_question": question}]

    out: dict[str, Any] = belirsizlik_denetimi.denetle(
        soru=question,
        katalog=catalog_data,
        konusma_turlari=turlar,
        hucre_eslesmeleri=hucre_eslesmeleri,
        model=model or DEFAULT_MODEL,
        ollama_url=ollama_url or DEFAULT_OLLAMA_URL,
        llm_kullan=use_llm_fallback,
    )
    out["_gate_sig"] = sig
    return out


def list_ollama_models(base_url: str | None = None) -> list[str]:
    """Yerel Ollama sunucusunda kurulu model adlarını listeler."""
    base = (base_url or DEFAULT_OLLAMA_URL).rstrip("/").replace("://localhost", "://127.0.0.1")
    try:
        req = urllib.request.Request(f"{base}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=0.6) as resp:
            if resp.status == 200:
                payload = json.loads(resp.read().decode("utf-8"))
                names = [str(m["name"]) for m in payload.get("models", []) if m.get("name")]
                if DEFAULT_MODEL in names:
                    names = [DEFAULT_MODEL] + [n for n in names if n != DEFAULT_MODEL]
                return names or [DEFAULT_MODEL]
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError) as exc:
        logger.debug("Ollama model listesi alınamadı (%s): %s", base, exc)
    return [DEFAULT_MODEL]


def extract_sql(text: str) -> str:
    """Model yanıtından `<think>` bloklarını ve Markdown SQL çitlerini temizler."""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
    fence = re.search(r"```(?:sql)?\s*(.*?)```", cleaned, flags=re.IGNORECASE | re.DOTALL)
    if fence:
        cleaned = fence.group(1).strip()
    return cleaned


def ask_model(
    prompt: str,
    system_prompt: str | None = None,
    model: str = DEFAULT_MODEL,
    base_url: str | None = None,
    timeout: int = 120,
    think: bool = False,
    num_predict: int = 512,
    num_ctx: int = 6144,
) -> str:
    """Yerel Ollama servisi üzerinden seçili modeli çağırır (thinking boş dönerse direct yedeğine düşer)."""
    url = (base_url or DEFAULT_OLLAMA_URL).rstrip("/") + "/api/generate"
    use_think = bool(think) and ("hati-glint" not in model.lower())

    def _call(with_think: bool, predict_limit: int, include_think_field: bool = True) -> str:
        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0,
                "num_ctx": num_ctx,
                "num_predict": predict_limit,
            },
        }
        if include_think_field:
            payload["think"] = with_think
        if system_prompt:
            payload["system"] = system_prompt

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return extract_sql(str(body.get("response", "")))

    try:
        try:
            out = _call(use_think, max(num_predict, 2048) if use_think else num_predict)
        except urllib.error.HTTPError as http_exc:
            if http_exc.code == 400:
                out = _call(False, num_predict, include_think_field=False)
            else:
                raise
        if not out and use_think:
            out = _call(False, 512)
        return out
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise ModelUnavailableError(f"Ollama erişilemiyor ({url}): {exc}") from exc
