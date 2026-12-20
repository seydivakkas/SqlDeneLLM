"""Kural Kapısı (F14): Aktif veri setinin gerçek şema, KPI, FK, kural ve değerleriyle hızlı belirsizlik denetimi."""

from __future__ import annotations

import re
from typing import Any

from sqldene import bilgi_tabani as knowledge, iliski_grafi as fk_graph

_SAYISAL_TIPLER = ("INT", "NUMERIC", "DECIMAL", "DOUBLE", "REAL", "FLOAT")
_TARIH_TIPLER = ("DATE", "TIMESTAMP", "TIME")


def _katalog_ozeti_cikar(katalog: dict[str, Any]) -> dict[str, Any]:
    tablolar = katalog.get("tables") or {}
    sayisal_sutunlar: list[tuple[str, str]] = []
    tarih_sutunlari: list[tuple[str, str]] = []
    metin_sutunlar: list[tuple[str, str]] = []
    ornek_degerler: list[tuple[str, str, str]] = []
    tum_sutunlar: set[str] = set()

    for t_adi, t_bilgi in tablolar.items():
        for s_adi, s_bilgi in (t_bilgi.get("columns") or {}).items():
            low = s_adi.lower()
            tum_sutunlar.add(knowledge.normalized(s_adi.replace("_", " ")))
            tip = str(s_bilgi.get("type", "TEXT")).upper()
            if any(nt in tip for nt in _SAYISAL_TIPLER):
                if low != "id" and not low.endswith(("_id", "_no", "_kod", "_kodu", "_key")):
                    sayisal_sutunlar.append((t_adi, s_adi))
            elif any(tt in tip for tt in _TARIH_TIPLER):
                tarih_sutunlari.append((t_adi, s_adi))
            else:
                metin_sutunlar.append((t_adi, s_adi))
                for orn in (s_bilgi.get("samples") or [])[:3]:
                    if isinstance(orn, str) and 2 <= len(orn.strip()) <= 40:
                        ornek_degerler.append((t_adi, s_adi, orn.strip()))

    onayli_kpilar = [k for k in (katalog.get("kpis") or []) if k.get("approved")]
    return {
        "tablolar": tablolar,
        "sayisal_sutunlar": sayisal_sutunlar,
        "tarih_sutunlari": tarih_sutunlari,
        "metin_sutunlar": metin_sutunlar,
        "ornek_degerler": ornek_degerler,
        "tum_sutunlar": tum_sutunlar,
        "onayli_kpilar": onayli_kpilar,
        "kurallar": katalog.get("business_rules") or [],
        "fkler": katalog.get("foreign_keys") or [],
    }


def gercek_secenekler(
    katalog: dict[str, Any],
    kategori: str,
    eslesen_tablolar: list[str] | None = None,
) -> list[str]:
    """Kullanıcıya yalnızca aktif veri setinde ve ilgili tablolarda gerçekten karşılanabilecek seçenekler üretir."""
    ozet = _katalog_ozeti_cikar(katalog)
    secenekler: list[str] = []

    if kategori == "zaman":
        if ozet["tarih_sutunlari"]:
            secenekler.extend(["son 1 ay için", "son 3 ay için", "bu yıl için", "tüm tarihler için"])
        return secenekler[:4]

    if kategori in {"varlik", "tablo"}:
        for t_adi in list(ozet["tablolar"].keys())[:4]:
            secenekler.append(f"{t_adi} tablosuna göre")
        return secenekler[:4]

    if kategori == "karsilastirma":
        degerler = [f"{d} ile" for _, _, d in ozet["ornek_degerler"][:3]]
        secenekler.extend(degerler)
        if not secenekler:
            for t_adi, s_adi in ozet["metin_sutunlar"][:2]:
                secenekler.append(f"{t_adi}.{s_adi} gruplarına göre")
        return list(dict.fromkeys(secenekler))[:4]

    if kategori == "sutun":
        for t_adi, s_adi in (ozet["sayisal_sutunlar"] + ozet["tarih_sutunlari"])[:4]:
            secenekler.append(f"{t_adi}.{s_adi} sütununa göre")
        return secenekler[:4]

    # metrik / genel: eşleşen tablolar + FK ile ulaşılabilen komşuları ve anlamlı metrik sütunlarını öne çıkar
    ilgili_tablolar = set(eslesen_tablolar or [])
    if ilgili_tablolar and ozet["fkler"]:
        for _ in range(2):
            yeni = set(ilgili_tablolar)
            for fk in ozet["fkler"]:
                ft = str(fk.get("from_table") or "")
                tt = str(fk.get("to_table") or "")
                if ft in ilgili_tablolar and tt:
                    yeni.add(tt)
                if tt in ilgili_tablolar and ft:
                    yeni.add(ft)
            ilgili_tablolar = yeni

    for kpi in ozet["onayli_kpilar"]:
        kpi_tbls = set(kpi.get("tables") or [])
        if not ilgili_tablolar or not kpi_tbls or (kpi_tbls & ilgili_tablolar):
            secenekler.append(f"{kpi['name']} değerine göre")

    _oncelik = ("ciro", "revenue", "net_amount", "amount", "tutar", "total", "maas", "salary", "kar", "profit", "quantity", "adet", "fiyat", "price", "puan", "score")

    def _sutun_onceligi(item: tuple[str, str]) -> tuple[int, int, str]:
        t_adi, s_adi = item
        low = s_adi.lower()
        in_scope = 0 if (not ilgili_tablolar or t_adi in ilgili_tablolar) else 1
        metric_rank = next((i for i, k in enumerate(_oncelik) if k in low), len(_oncelik))
        return (in_scope, metric_rank, s_adi)

    sirali_sayisal = sorted(ozet["sayisal_sutunlar"], key=_sutun_onceligi)
    for _, s_adi in sirali_sayisal[:2]:
        secenekler.append(f"{s_adi} toplamına göre")
        if len(secenekler) < 3:
            secenekler.append(f"{s_adi} ortalamasına göre")
    secenekler.append("kayıt sayısına göre")
    return list(dict.fromkeys(secenekler))[:4]


def _rag01_eslesmeleri(soru: str, katalog: dict[str, Any], ozet: dict[str, Any]) -> tuple[list[str], list[str], bool, int]:
    """RAG-01 kavram eşlemesini (TR sözlük + ek kırpma + örnek değerler) kapıya da uygular.

    Kapı yalnızca İngilizce tablo/sütun adlarını Türkçe soruda aradığında `lab` gibi şemalarda
    "Ürünleri listele" ya da "kalem başına ortalama net tutar" gibi açık sorular SUSPECT'e
    düşüyordu; oysa RAG-01 aynı soruyu `products` / `order_items.net_amount` ile eşleyebiliyor.
    Dönen değerler: eşleşen tablolar, doğrudan tablo eşleşmeleri, metrik/sayısal sütun eşleşmesi var mı, değer eşleşme sayısı.
    """
    tablolar = list((ozet.get("tablolar") or {}).keys())
    if not tablolar:
        return [], [], False, 0
    try:
        items = knowledge.dynamic_synonyms_for_catalog(katalog, extra_synonyms=katalog.get("synonyms"))
        baglantilar = knowledge.query_links(soru, items=items)
    except (KeyError, ValueError, TypeError, OSError):
        return [], [], False, 0

    sayisal = {f"{t}.{s}".lower() for t, s in ozet.get("sayisal_sutunlar", [])}
    eslesen: list[str] = []
    dogrudan_tablolar: list[str] = []
    metrik_var = False
    deger_sayisi = 0
    for lnk in baglantilar:
        hedef = str(lnk.get("target", ""))
        hedef_low = hedef.lower()
        tip = str(lnk.get("type", ""))
        for t in tablolar:
            if re.search(rf"(?<![\w.]){re.escape(t.lower())}(?!\w)", hedef_low):
                if t not in eslesen:
                    eslesen.append(t)
                if tip == "table" and t not in dogrudan_tablolar:
                    dogrudan_tablolar.append(t)
        # Yalnızca gerçekten sayısal bir sütuna bağlanan kavram "ölçüt belirtilmiş" sayılır;
        # ör. sözlükteki "en iyi müşteri" → customers.customer_name ölçüt değildir.
        if any(col in hedef_low for col in sayisal):
            metrik_var = True
        if tip in {"value", "value_match"}:
            deger_sayisi += 1
    return eslesen, dogrudan_tablolar, metrik_var, deger_sayisi


def _eslesen_varliklar(soru_norm: str, ozet: dict[str, Any], hucre_eslesmeleri: list[dict[str, Any]] | None) -> tuple[list[str], int]:
    eslesen_tablolar: list[str] = []
    for t_adi, t_bilgi in ozet["tablolar"].items():
        t_norm = knowledge.normalized(t_adi.replace("_", " "))
        if t_norm and (t_norm in soru_norm or knowledge.stem_tr(t_adi) in soru_norm.split()):
            eslesen_tablolar.append(t_adi)
            continue
        for s_adi in (t_bilgi.get("columns") or {}).keys():
            s_norm = knowledge.normalized(s_adi.replace("_", " "))
            if len(s_norm) >= 3 and s_norm in soru_norm:
                eslesen_tablolar.append(t_adi)
                break

    for hm in hucre_eslesmeleri or []:
        t = hm.get("table")
        if t and t in ozet["tablolar"] and t not in eslesen_tablolar:
            eslesen_tablolar.append(t)

    deger_sayisi = len(hucre_eslesmeleri or [])
    for _, _, d in ozet["ornek_degerler"]:
        d_norm = knowledge.normalized(d)
        if len(d_norm) >= 3 and d_norm in soru_norm:
            deger_sayisi += 1

    return list(dict.fromkeys(eslesen_tablolar)), deger_sayisi


def incele(
    soru: str,
    katalog: dict[str, Any] | None = None,
    konusma_turlari: list[dict[str, Any]] | None = None,
    hucre_eslesmeleri: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Soru belirsizliğini 9 kategoride inceler: CLEAR, AMBIGUOUS veya SUSPECT döndürür."""
    soru_norm = knowledge.normalized(soru)
    if not soru_norm:
        return {
            "karar": "AMBIGUOUS",
            "kategori": "genel",
            "neden": "Lütfen geçerli bir Türkçe soru girin.",
            "secenekler": [],
        }

    kat = katalog or {"schema": "lab", "tables": {}, "foreign_keys": [], "kpis": [], "business_rules": []}
    ozet = _katalog_ozeti_cikar(kat)
    turlar = list(konusma_turlari or [])
    kelimeler = soru_norm.split()

    # 1. Konuşma bağlamı belirsizliği (önceki tur yokken zamir/takip ifadesi)
    zamir_takip = ("bunlardan", "bunlarin", "onlarin", "onlari", "bunun", "onun", "peki")
    if not turlar and any(z in kelimeler for z in zamir_takip):
        return {
            "karar": "AMBIGUOUS",
            "kategori": "konusma_baglami",
            "neden": "Sorunuz önceki bir konuşmaya atıf yapıyor ancak aktif konuşma bağlamında önceki tur bulunmuyor.",
            "secenekler": gercek_secenekler(kat, "varlik"),
        }

    eslesen_tablolar, deger_sayisi = _eslesen_varliklar(soru_norm, ozet, hucre_eslesmeleri)
    rag_tablolar, rag_dogrudan_tablolar, rag_metrik_var, rag_deger_sayisi = _rag01_eslesmeleri(soru, kat, ozet)
    for t in rag_tablolar:
        if t not in eslesen_tablolar:
            eslesen_tablolar.append(t)
    deger_sayisi = max(deger_sayisi, rag_deger_sayisi)

    # 2. Genel varlık/kapsam belirsizliği (çok kısa genel eylem sorusunda doğrudan tablo/varlık adı yoksa)
    dogrudan_tablo_var = bool(rag_dogrudan_tablolar) or any(
        knowledge.normalized(t.replace("_", " ")) in soru_norm
        or knowledge.stem_tr(t) in kelimeler
        for t in ozet["tablolar"]
    )
    if (
        not turlar
        and len(kelimeler) <= 3
        and any(w in kelimeler for w in ("goster", "listele", "ver", "getir"))
        and not dogrudan_tablo_var
    ):
        return {
            "karar": "AMBIGUOUS",
            "kategori": "varlik",
            "neden": "Hangi tablo veya kapsam (özet toplam / detay kayıt) istendiği net değil.",
            "secenekler": gercek_secenekler(kat, "varlik", eslesen_tablolar=eslesen_tablolar),
        }

    # 3. Karşılaştırma belirsizliği (tek varlık/değerle "karşılaştır")
    if any(k in soru_norm for k in ("karsilastir", "kiyasla", "farki nedir")) and deger_sayisi < 2 and len(eslesen_tablolar) < 2:
        return {
            "karar": "AMBIGUOUS",
            "kategori": "karsilastirma",
            "neden": "Karşılaştırma için en az iki grup, dönem veya değer belirtilmelidir.",
            "secenekler": gercek_secenekler(kat, "karsilastirma"),
        }

    # 4. Zaman belirsizliği (belirsiz dönem + somut tarih yok)
    somut_zaman = bool(
        re.search(r"\b20\d{2}\b", soru_norm)
        or any(z in soru_norm for z in ("gecen ay", "bu ay", "bu yil", "gecen yil", "son 3 ay", "son 6 ay", "son 7 gun", "bugun", "dun"))
    )
    belirsiz_zaman = any(z in soru_norm for z in ("son donem", "mali donem", "son zamanlarda", "gecen donem"))
    if (ozet["tarih_sutunlari"] or not ozet["tablolar"]) and belirsiz_zaman and not somut_zaman:
        return {
            "karar": "AMBIGUOUS",
            "kategori": "zaman",
            "neden": "Belirtilen dönemin tarih aralığı net değil. Hangi zaman aralığını inceleyelim?",
            "secenekler": gercek_secenekler(kat, "zaman"),
        }

    # 5. Metrik / sıralama belirsizliği (somut sayısal sütun veya KPI adı yoksa; tek başına "ortalama"/"toplam" ölçüt değildir)
    metrik_terimleri = set(ozet["tum_sutunlar"]) | {
        "ciro", "cirosu", "maas", "maasi", "tutar", "tutari", "fiyat", "maliyet",
        "kar", "kari", "adet", "miktar", "puan", "not", "ucret", "butce", "gun",
    }
    for kpi in ozet["onayli_kpilar"]:
        metrik_terimleri.add(knowledge.normalized(kpi.get("name", "")))
        for es in kpi.get("synonyms", []):
            metrik_terimleri.add(knowledge.normalized(es))
    metrik_var = rag_metrik_var or any(
        m and re.search(rf"\b{re.escape(m)}\b", soru_norm)
        for m in metrik_terimleri
    )

    belirsiz_metrik_kaliplari = (
        r"\b(en iyi|en kotu|en basarili|en yuksek|en dusuk|performans\w*|karlilik\w*)\b",
        r"\b(ortalama|toplam)\s+(ne kadar|nedir)\b",
        r"\ben\s+(?:cok|az)\s+\w+\s+(?:hangisi|kim|ne)\b",
    )
    zamirle_bagli = any(z in kelimeler for z in zamir_takip)
    if (not turlar or not zamirle_bagli) and not metrik_var and any(re.search(p, soru_norm) for p in belirsiz_metrik_kaliplari):
        hedef_txt = f"'{', '.join(eslesen_tablolar)}' için " if eslesen_tablolar else ""
        return {
            "karar": "AMBIGUOUS",
            "kategori": "metrik",
            "neden": f"{hedef_txt}sıralama veya hesaplama için hangi ölçütün kullanılacağı belirtilmemiş.",
            "secenekler": gercek_secenekler(kat, "metrik", eslesen_tablolar=eslesen_tablolar),
        }

    # 6. Tablo ilişkisi (JOIN belirsizliği)
    if len(eslesen_tablolar) >= 2 and ozet["fkler"]:
        plan = fk_graph.connection_plan(eslesen_tablolar, ozet["fkler"])
        if plan.get("ambiguities"):
            amb = plan["ambiguities"][0]
            yollar = [" → ".join(p) for p in amb.get("paths", [])[:3]]
            return {
                "karar": "AMBIGUOUS",
                "kategori": "tablo_iliskisi",
                "neden": f"`{amb.get('target')}` tablosuna bağlanmak için birden fazla eşit uzunlukta ilişki yolu var.",
                "secenekler": yollar or gercek_secenekler(kat, "varlik"),
            }

    # 7. Şüpheli durumlar (yalnızca bu durumlarda Aktif LLM çağrılabilir)
    # 7a. Çok kısa soruda aktif veri setinden hiç tablo/sütun/KPI/değer eşleşmemesi
    if not turlar and len(ozet["tablolar"]) >= 2 and len(kelimeler) <= 4 and not eslesen_tablolar and not metrik_var and deger_sayisi == 0:
        return {
            "karar": "SUSPECT",
            "kategori": "tablo",
            "neden": "Sorunuz kısa ve aktif veri setindeki belirli bir tablo veya sütunla doğrudan eşleşmedi.",
            "secenekler": gercek_secenekler(kat, "varlik"),
        }

    # 7b. Birden fazla sayısal sütunun aynı genel isimle çakışması (ör. birden fazla tabloda tutar/tarih)
    if not turlar and len(ozet["sayisal_sutunlar"]) >= 3 and any(w in kelimeler for w in ("tutar", "deger", "miktar")) and len(eslesen_tablolar) == 0:
        return {
            "karar": "SUSPECT",
            "kategori": "sutun",
            "neden": "Veri setinde birden fazla sayısal sütun bulunuyor; hangi sütunu kastettiğiniz net değil.",
            "secenekler": gercek_secenekler(kat, "sutun"),
        }

    return {
        "karar": "CLEAR",
        "kategori": "",
        "neden": "",
        "secenekler": [],
    }


def niyet_analizi(
    soru: str,
    katalog: dict[str, Any] | None = None,
    konusma_turlari: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Türkçe sorunun varlık, ölçüm, filtre, tarih, sıralama, gruplama, ilk-N, karşılaştırma ve takip bileşenlerini çıkarır."""
    from sqldene import zaman_cozumleyici as temporal

    soru_norm = knowledge.normalized(soru)
    kat = katalog or {"schema": "lab", "tables": {}, "foreign_keys": [], "kpis": [], "business_rules": []}
    ozet = _katalog_ozeti_cikar(kat)
    eslesen_tablolar, _ = _eslesen_varliklar(soru_norm, ozet, None)
    rag_tablolar, _, _, _ = _rag01_eslesmeleri(soru, kat, ozet)
    varliklar = list(dict.fromkeys(eslesen_tablolar + rag_tablolar))

    metrik_adaylari = ("toplam", "ortalama", "sayisi", "sayisini", "adedi", "kac", "ciro", "cirosu", "maas", "tutar", "maliyet", "kar")
    metrikler = [m for m in metrik_adaylari if re.search(rf"\b{m}\b", soru_norm)]
    for kpi in ozet["onayli_kpilar"]:
        k_norm = knowledge.normalized(kpi.get("name", ""))
        if k_norm and k_norm in soru_norm and kpi["name"] not in metrikler:
            metrikler.append(kpi["name"])

    filtre_isaretleri = ("sadece", "yalnizca", "haric", "disinda", "olmayan", "olan", "tamamlanan", "iptal", "istanbul", "ankara", "trabzon")
    filtreler = [f for f in filtre_isaretleri if re.search(rf"\b{f}\b", soru_norm)]

    tarih = temporal.resolve_temporal(soru)
    siralama = "azalan" if re.search(r"\b(azalan|en yuksek|en cok|en fazla)\b", soru_norm) else (
        "artan" if re.search(r"\b(artan|en dusuk|en az)\b", soru_norm) else None
    )
    gruplama = bool(re.search(r"\b(gore|bazinda|kiriliminda|grupla|sehirler\w*|kategoriler\w*|departmanlar\w*)\b", soru_norm))

    ilk_n: int | None = None
    m_ilk = re.search(r"\bilk\s+(\d+|bir|iki|uc|dort|bes|on)\b", soru_norm)
    if m_ilk:
        tr_nums = {"bir": 1, "iki": 2, "uc": 3, "dort": 4, "bes": 5, "on": 10}
        raw_n = m_ilk.group(1)
        ilk_n = int(raw_n) if raw_n.isdigit() else tr_nums.get(raw_n)

    karsilastirma = bool(re.search(r"\b(karsilastir|kiyasla|farki nedir|gore orani)\b", soru_norm))
    takip_kosulu = bool(konusma_turlari) and any(
        re.search(rf"\b{w}\b", soru_norm) for w in ("sadece", "peki", "bunlarin", "onlarin", "ilk", "azalan", "artan")
    )

    return {
        "varliklar": varliklar,
        "metrikler": metrikler,
        "filtreler": filtreler,
        "tarih": tarih,
        "siralama": siralama,
        "gruplama": gruplama,
        "ilk_n": ilk_n,
        "karsilastirma": karsilastirma,
        "takip_kosulu": takip_kosulu,
    }
