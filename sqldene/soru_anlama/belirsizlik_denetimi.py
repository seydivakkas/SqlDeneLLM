"""Belirsizlik Denetimi (F14): Kural kapısı + şüpheli sorularda Aktif LLM hibrit orkestratörü."""

from __future__ import annotations

from typing import Any

from sqldene.soru_anlama import kural_kapisi, model_denetimi


def denetle(
    soru: str,
    katalog: dict[str, Any] | None = None,
    konusma_turlari: list[dict[str, Any]] | None = None,
    hucre_eslesmeleri: list[dict[str, Any]] | None = None,
    model: str | None = None,
    ollama_url: str | None = None,
    llm_kullan: bool = True,
) -> dict[str, Any]:
    """Önce kural kapısını çalıştırır; yalnızca SUSPECT durumlarda Aktif LLM'e başvurur (fail-closed)."""
    kural_sonuc = kural_kapisi.incele(
        soru=soru,
        katalog=katalog,
        konusma_turlari=konusma_turlari,
        hucre_eslesmeleri=hucre_eslesmeleri,
    )
    karar = kural_sonuc["karar"]

    if karar == "CLEAR":
        return {
            "status": "OK",
            "route": "PROCEED",
            "karar": "CLEAR",
            "kategori": "",
            "reason": "",
            "clarification_options": [],
            "kaynak": "kural_kapisi",
        }

    if karar == "AMBIGUOUS":
        return {
            "status": "NEEDS_CLARIFICATION",
            "route": "STOP_L2",
            "karar": "AMBIGUOUS",
            "kategori": kural_sonuc.get("kategori", "genel"),
            "reason": kural_sonuc.get("neden", "Sorunuz netleştirme gerektiriyor."),
            "clarification_options": kural_sonuc.get("secenekler", []),
            "kaynak": "kural_kapisi",
        }

    # SUSPECT -> En fazla 1 kez Aktif LLM denetimi; model yoksa/hata verirse fail-closed AMBIGUOUS
    if llm_kullan:
        model_sonuc = model_denetimi.incele(
            soru=soru,
            katalog=katalog or {},
            suphe_nedeni=kural_sonuc.get("neden", ""),
            kategori=kural_sonuc.get("kategori", "genel"),
            secenek_adaylari=kural_sonuc.get("secenekler", []),
            model=model,
            ollama_url=ollama_url,
        )
        if model_sonuc["karar"] == "CLEAR":
            return {
                "status": "OK",
                "route": "PROCEED",
                "karar": "CLEAR",
                "kategori": "",
                "reason": "",
                "clarification_options": [],
                "kaynak": model_sonuc.get("kaynak", "aktif_llm_denetimi"),
            }
        return {
            "status": "NEEDS_CLARIFICATION",
            "route": "STOP_L2_LLM",
            "karar": "AMBIGUOUS",
            "kategori": model_sonuc.get("kategori", kural_sonuc.get("kategori", "genel")),
            "reason": model_sonuc.get("neden", kural_sonuc.get("neden", "Netleştirme gerekiyor.")),
            "clarification_options": model_sonuc.get("secenekler", kural_sonuc.get("secenekler", [])),
            "kaynak": model_sonuc.get("kaynak", "aktif_llm_denetimi"),
        }

    # LLM kapalıyken SUSPECT asla CLEAR sayılmaz (fail-closed)
    return {
        "status": "NEEDS_CLARIFICATION",
        "route": "STOP_L2",
        "karar": "AMBIGUOUS",
        "kategori": kural_sonuc.get("kategori", "genel"),
        "reason": kural_sonuc.get("neden", "Sorunuzdaki belirsizliği netleştirin."),
        "clarification_options": kural_sonuc.get("secenekler", []),
        "kaynak": "kural_kapisi_fail_closed",
    }
