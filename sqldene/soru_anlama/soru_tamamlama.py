"""Soru Tamamlama (F14): Kullanıcının netleştirme cevabını ilk soruyla doğal biçimde birleştirir."""

from __future__ import annotations


def tamamla(ilk_soru: str, kullanici_cevabi: str, kategori: str = "") -> str:
    """İlk soruyu kullanıcının seçtiği seçenek veya serbest metin cevabıyla birleştirir."""
    temel = (ilk_soru or "").strip().rstrip("?.! ")
    cevap = (kullanici_cevabi or "").strip()
    if not temel:
        return cevap
    if not cevap:
        return ilk_soru.strip()

    kat_etiket = {
        "metrik": "Ölçüt",
        "zaman": "Dönem",
        "varlik": "Kapsam",
        "tablo": "Tablo",
        "sutun": "Sütun",
        "karsilastirma": "Karşılaştırma",
        "tablo_iliskisi": "İlişki yolu",
    }.get(kategori, "Netleştirme")

    return f"{temel} ({kat_etiket}: {cevap})"
