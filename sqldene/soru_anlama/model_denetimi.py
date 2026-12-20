"""Model Denetimi (F14): Yalnızca şüpheli sorularda Aktif LLM ile tek çağrılık belirsizlik denetimi (Fail-Closed)."""

from __future__ import annotations

import json
import re
import urllib.request
from typing import Any


def _katalog_metni(katalog: dict[str, Any]) -> str:
    satirlar: list[str] = []
    for t_adi, t_bilgi in (katalog.get("tables") or {}).items():
        sutunlar = ", ".join(
            f"{c} ({info.get('type', 'TEXT')})"
            for c, info in list((t_bilgi.get("columns") or {}).items())[:8]
        )
        satirlar.append(f"- {t_adi}: {t_bilgi.get('description', '')} | Sütunlar: {sutunlar}")
    kpilar = [k.get("name", "") for k in (katalog.get("kpis") or []) if k.get("approved")]
    if kpilar:
        satirlar.append(f"- Onaylı KPI'lar: {', '.join(kpilar)}")
    kurallar = [r.get("title", r.get("rule", "")) for r in (katalog.get("business_rules") or [])[:4]]
    if kurallar:
        satirlar.append(f"- İş Kuralları: {', '.join(kurallar)}")
    return "\n".join(satirlar)


def incele(
    soru: str,
    katalog: dict[str, Any],
    suphe_nedeni: str = "",
    kategori: str = "genel",
    secenek_adaylari: list[str] | None = None,
    model: str | None = None,
    ollama_url: str | None = None,
) -> dict[str, Any]:
    """Şüpheli soru için Aktif LLM'e en fazla 1 kez sorar; model çalışmazsa fail-closed olarak AMBIGUOUS döner."""
    adaylar = list(secenek_adaylari or [])
    fail_closed = {
        "karar": "AMBIGUOUS",
        "kategori": kategori or "genel",
        "neden": suphe_nedeni or "Sorunuzda birden fazla olası yorum bulundu; lütfen hangi tablo veya ölçütü kastettiğinizi seçin.",
        "secenekler": adaylar,
        "kaynak": "model_erisim_yok_fail_closed",
    }
    if not model or not ollama_url:
        return fail_closed

    sematik_ozet = _katalog_metni(katalog)
    prompt = (
        "Sen bir Text-to-SQL belirsizlik denetçisisin. Aşağıdaki veritabanı şemasına göre kullanıcı sorusu "
        "SQL üretmek için yeterince açık mı yoksa netleştirme gerektiriyor mu?\n"
        "Cevabı değiştirmeyen küçük ayrıntılar için gereksiz soru sorma.\n\n"
        f"Aktif Veri Seti Şeması:\n{sematik_ozet}\n\n"
        f"Şüphe Nedeni: {suphe_nedeni}\n"
        f"Kullanıcı Sorusu: {soru.strip()}\n\n"
        'Yalnızca geçerli tek satır JSON döndür:\n'
        '{"belirsiz": false} veya {"belirsiz": true, "kategori": "tablo|sutun|metrik|zaman|varlik", '
        '"netlestirme_sorusu": "kısa Türkçe soru", "secenekler": ["seçenek 1", "seçenek 2"]}'
    )

    try:
        url = ollama_url.rstrip("/") + "/api/generate"
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "think": False,
            "options": {"temperature": 0, "num_predict": 180},
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw_txt = json.loads(resp.read().decode("utf-8")).get("response", "")
            m = re.search(r"\{.*\}", raw_txt, flags=re.DOTALL)
            if not m:
                return fail_closed
            veri = json.loads(m.group(0))
            if veri.get("belirsiz") is False:
                return {
                    "karar": "CLEAR",
                    "kategori": "",
                    "neden": "",
                    "secenekler": [],
                    "kaynak": "aktif_llm_denetimi",
                }
            if veri.get("belirsiz") is True:
                llm_secenek = [str(s).strip() for s in (veri.get("secenekler") or []) if str(s).strip()][:4]
                return {
                    "karar": "AMBIGUOUS",
                    "kategori": str(veri.get("kategori") or kategori or "genel"),
                    "neden": str(veri.get("netlestirme_sorusu") or fail_closed["neden"]).strip(),
                    "secenekler": llm_secenek or adaylar,
                    "kaynak": "aktif_llm_denetimi",
                }
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        return fail_closed

    return fail_closed
