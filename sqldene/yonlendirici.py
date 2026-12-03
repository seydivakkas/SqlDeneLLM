"""Hibrit Mod Yönlendiricisi: Basit soruları Direct, karmaşık soruları Thinking moduna yönlendirir."""

from __future__ import annotations

import re
from typing import Any

from sqldene import bilgi_tabani as knowledge

_COMPLEX_PATTERNS = (
    r"\bgore\b",
    r"\bbazinda\b",
    r"\bdagilim",
    r"\btrend",
    r"\baylik\b",
    r"\byillik\b",
    r"\bsira\s+numara",
    r"\bsirala",
    r"\bilk\s+\d+",
    r"\ben\s+(cok|yuksek|fazla|az|dusuk)\s+\d*",
    r"\bfazla\s+satilan",
    r"\buzerinde\b",
    r"\baltinda\b",
    r"\boran",
    r"\bmarj",
    r"\bkarsilastir",
    r"\bbrut\s+kar",
    r"\bortalama\s+siparis",
)


def route_query(
    question: str,
    selected_tables: list[str] | None = None,
    override: str = "auto",
) -> dict[str, Any]:
    """Sorunun karmaşıklığını analiz ederek 'direct' (hızlı) veya 'thinking' (derin) mod seçer."""
    if override in {"direct", "thinking"}:
        return {
            "mode": override,
            "think": override == "thinking",
            "reason": f"Kullanıcı seçimi: {override}",
            "num_predict": 2048 if override == "thinking" else 512,
        }

    q_norm = knowledge.normalized(question)
    tables = list(dict.fromkeys(selected_tables or []))
    reasons: list[str] = []

    if len(tables) > 1:
        reasons.append(f"çoklu tablo / JOIN ({len(tables)} tablo)")

    matched_cues = [pat for pat in _COMPLEX_PATTERNS if re.search(pat, q_norm)]
    if matched_cues:
        reasons.append("gruplama / sıralama / oran kalıbı")

    if reasons:
        return {
            "mode": "thinking",
            "think": True,
            "reason": "Karmaşık sorgu tespit edildi (" + ", ".join(reasons) + ") → Thinking mod",
            "num_predict": 2048,
        }

    return {
        "mode": "direct",
        "think": False,
        "reason": "Tek tabloluk / doğrudan metrik sorusu → Direct (hızlı) mod",
        "num_predict": 512,
    }
