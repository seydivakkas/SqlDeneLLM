"""Merkezi Türkçe Sorgu Durum Makinesi (FAZ 01 — F01.02)."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any


class SorguDurumu(str, Enum):
    """Sorgu yaşam döngüsü için merkezi, tip güvenli Türkçe durum kodları."""

    SORU_ALINDI = "SORU_ALINDI"
    REDDEDILDI = "REDDEDILDI"
    NETLESTIRME_GEREKLI = "NETLESTIRME_GEREKLI"
    BILGI_GETIRME_BASARISIZ = "BILGI_GETIRME_BASARISIZ"
    BAGLAM_GECERSIZ = "BAGLAM_GECERSIZ"
    BAGLAM_BUTCESI_ASILDI = "BAGLAM_BUTCESI_ASILDI"
    BAGLAM_CELISKISI = "BAGLAM_CELISKISI"
    MODEL_ERISILEMIYOR = "MODEL_ERISILEMIYOR"
    SQL_URETILDI = "SQL_URETILDI"
    DOGRULAMA_BASARISIZ = "DOGRULAMA_BASARISIZ"
    IS_KURALI_IHLALI = "IS_KURALI_IHLALI"
    SORGU_PLANI_BASARISIZ = "SORGU_PLANI_BASARISIZ"
    MALIYET_SINIRI_ASILDI = "MALIYET_SINIRI_ASILDI"
    SQL_HAZIR = "SQL_HAZIR"
    ONAY_BEKLENIYOR = "ONAY_BEKLENIYOR"
    CALISTIRILIYOR = "CALISTIRILIYOR"
    CEVAPLANDI = "CEVAPLANDI"
    VERI_BULUNAMADI = "VERI_BULUNAMADI"
    SONUC_KIRPILDI = "SONUC_KIRPILDI"
    VERITABANINA_ERISILEMIYOR = "VERITABANINA_ERISILEMIYOR"
    CALISTIRMA_HATASI = "CALISTIRMA_HATASI"
    ONARIM_HAKKI_TUKENDI = "ONARIM_HAKKI_TUKENDI"
    IPTAL_EDILDI = "IPTAL_EDILDI"
    DEMO_REFERANSI = "DEMO_REFERANSI"


DURUM_ACIKLAMALARI: dict[SorguDurumu, str] = {
    SorguDurumu.SORU_ALINDI: "Kullanıcı sorusu alındı.",
    SorguDurumu.REDDEDILDI: "Soru veya sorgu güvenlik nedeniyle reddedildi.",
    SorguDurumu.NETLESTIRME_GEREKLI: "Sorunun netleştirilmesi gerekiyor.",
    SorguDurumu.BILGI_GETIRME_BASARISIZ: "Gerekli RAG bilgileri getirilemedi.",
    SorguDurumu.BAGLAM_GECERSIZ: "Oluşturulan bağlam geçersiz.",
    SorguDurumu.BAGLAM_BUTCESI_ASILDI: "Modelin bağlam kapasitesi aşıldı.",
    SorguDurumu.BAGLAM_CELISKISI: "Bağlam bilgilerinde çelişki bulundu.",
    SorguDurumu.MODEL_ERISILEMIYOR: "Yerel yapay zekâ modeline erişilemiyor.",
    SorguDurumu.SQL_URETILDI: "SQL sorgusu üretildi.",
    SorguDurumu.DOGRULAMA_BASARISIZ: "SQL doğrulaması başarısız oldu.",
    SorguDurumu.IS_KURALI_IHLALI: "Zorunlu iş kuralı ihlal edildi.",
    SorguDurumu.SORGU_PLANI_BASARISIZ: "EXPLAIN sorgu planı oluşturulamadı.",
    SorguDurumu.MALIYET_SINIRI_ASILDI: "Sorgu maliyet sınırını aştı.",
    SorguDurumu.SQL_HAZIR: "SQL doğrulandı ve çalıştırılmaya hazır.",
    SorguDurumu.ONAY_BEKLENIYOR: "Kullanıcı onayı bekleniyor.",
    SorguDurumu.CALISTIRILIYOR: "SQL sorgusu çalıştırılıyor.",
    SorguDurumu.CEVAPLANDI: "Sorgu başarıyla cevaplandı.",
    SorguDurumu.VERI_BULUNAMADI: "Sorguya uygun veri bulunamadı.",
    SorguDurumu.SONUC_KIRPILDI: "Sonuç satır sınırı nedeniyle kısaltıldı.",
    SorguDurumu.VERITABANINA_ERISILEMIYOR: "PostgreSQL bağlantısı kurulamadı.",
    SorguDurumu.CALISTIRMA_HATASI: "SQL yürütülürken hata oluştu.",
    SorguDurumu.ONARIM_HAKKI_TUKENDI: "İzin verilen SQL onarım denemeleri tükendi.",
    SorguDurumu.IPTAL_EDILDI: "İşlem kullanıcı tarafından iptal edildi.",
    SorguDurumu.DEMO_REFERANSI: "Gerçek model çıktısı yerine demo referansı gösteriliyor.",
}

ESKI_DURUM_ESLEME: dict[str, SorguDurumu] = {
    "RECEIVED": SorguDurumu.SORU_ALINDI,
    "REJECTED": SorguDurumu.REDDEDILDI,
    "NEEDS_CLARIFICATION": SorguDurumu.NETLESTIRME_GEREKLI,
    "RETRIEVAL_FAILED": SorguDurumu.BILGI_GETIRME_BASARISIZ,
    "CONTEXT_INVALID": SorguDurumu.BAGLAM_GECERSIZ,
    "CONTEXT_BUDGET_EXCEEDED": SorguDurumu.BAGLAM_BUTCESI_ASILDI,
    "CONTEXT_CONFLICT": SorguDurumu.BAGLAM_CELISKISI,
    "MODEL_UNAVAILABLE": SorguDurumu.MODEL_ERISILEMIYOR,
    "SQL_GENERATED": SorguDurumu.SQL_URETILDI,
    "VALIDATION_FAILED": SorguDurumu.DOGRULAMA_BASARISIZ,
    "BUSINESS_RULE_VIOLATION": SorguDurumu.IS_KURALI_IHLALI,
    "EXPLAIN_FAILED": SorguDurumu.SORGU_PLANI_BASARISIZ,
    "COST_LIMIT_EXCEEDED": SorguDurumu.MALIYET_SINIRI_ASILDI,
    "SQL_READY": SorguDurumu.SQL_HAZIR,
    "WAITING_APPROVAL": SorguDurumu.ONAY_BEKLENIYOR,
    "EXECUTING": SorguDurumu.CALISTIRILIYOR,
    "ANSWERED": SorguDurumu.CEVAPLANDI,
    "NO_DATA": SorguDurumu.VERI_BULUNAMADI,
    "RESULT_TRUNCATED": SorguDurumu.SONUC_KIRPILDI,
    "DATABASE_UNAVAILABLE": SorguDurumu.VERITABANINA_ERISILEMIYOR,
    "EXECUTION_ERROR": SorguDurumu.CALISTIRMA_HATASI,
    "RETRY_BUDGET_EXHAUSTED": SorguDurumu.ONARIM_HAKKI_TUKENDI,
    "CANCELLED": SorguDurumu.IPTAL_EDILDI,
    "DEMO_REFERENCE": SorguDurumu.DEMO_REFERANSI,
}

YENI_ESKI_ESLEME: dict[SorguDurumu, str] = {v: k for k, v in ESKI_DURUM_ESLEME.items()}

GECERLI_GECISLER: dict[SorguDurumu, frozenset[SorguDurumu]] = {
    SorguDurumu.SORU_ALINDI: frozenset({
        SorguDurumu.REDDEDILDI,
        SorguDurumu.NETLESTIRME_GEREKLI,
        SorguDurumu.BILGI_GETIRME_BASARISIZ,
        SorguDurumu.BAGLAM_GECERSIZ,
        SorguDurumu.BAGLAM_BUTCESI_ASILDI,
        SorguDurumu.BAGLAM_CELISKISI,
        SorguDurumu.MODEL_ERISILEMIYOR,
        SorguDurumu.SQL_URETILDI,
        SorguDurumu.IPTAL_EDILDI,
        SorguDurumu.DEMO_REFERANSI,
    }),
    SorguDurumu.SQL_URETILDI: frozenset({
        SorguDurumu.DOGRULAMA_BASARISIZ,
        SorguDurumu.IS_KURALI_IHLALI,
        SorguDurumu.SORGU_PLANI_BASARISIZ,
        SorguDurumu.MALIYET_SINIRI_ASILDI,
        SorguDurumu.SQL_HAZIR,
        SorguDurumu.ONAY_BEKLENIYOR,
        SorguDurumu.ONARIM_HAKKI_TUKENDI,
        SorguDurumu.REDDEDILDI,
        SorguDurumu.IPTAL_EDILDI,
    }),
    SorguDurumu.DOGRULAMA_BASARISIZ: frozenset({
        SorguDurumu.SQL_URETILDI,
        SorguDurumu.ONARIM_HAKKI_TUKENDI,
        SorguDurumu.MODEL_ERISILEMIYOR,
        SorguDurumu.REDDEDILDI,
        SorguDurumu.IPTAL_EDILDI,
    }),
    SorguDurumu.IS_KURALI_IHLALI: frozenset({
        SorguDurumu.SQL_URETILDI,
        SorguDurumu.ONARIM_HAKKI_TUKENDI,
        SorguDurumu.IPTAL_EDILDI,
    }),
    SorguDurumu.SQL_HAZIR: frozenset({
        SorguDurumu.ONAY_BEKLENIYOR,
        SorguDurumu.CALISTIRILIYOR,
        SorguDurumu.DOGRULAMA_BASARISIZ,
        SorguDurumu.IPTAL_EDILDI,
        SorguDurumu.DEMO_REFERANSI,
    }),
    SorguDurumu.ONAY_BEKLENIYOR: frozenset({
        SorguDurumu.CALISTIRILIYOR,
        SorguDurumu.DOGRULAMA_BASARISIZ,
        SorguDurumu.IPTAL_EDILDI,
        SorguDurumu.DEMO_REFERANSI,
    }),
    SorguDurumu.CALISTIRILIYOR: frozenset({
        SorguDurumu.CEVAPLANDI,
        SorguDurumu.VERI_BULUNAMADI,
        SorguDurumu.SONUC_KIRPILDI,
        SorguDurumu.VERITABANINA_ERISILEMIYOR,
        SorguDurumu.CALISTIRMA_HATASI,
        SorguDurumu.DEMO_REFERANSI,
    }),
    SorguDurumu.CEVAPLANDI: frozenset({SorguDurumu.CALISTIRILIYOR}),
    SorguDurumu.VERI_BULUNAMADI: frozenset({SorguDurumu.CALISTIRILIYOR}),
    SorguDurumu.SONUC_KIRPILDI: frozenset({SorguDurumu.CALISTIRILIYOR}),
    SorguDurumu.REDDEDILDI: frozenset(),
    SorguDurumu.NETLESTIRME_GEREKLI: frozenset(),
    SorguDurumu.BILGI_GETIRME_BASARISIZ: frozenset(),
    SorguDurumu.BAGLAM_GECERSIZ: frozenset(),
    SorguDurumu.BAGLAM_BUTCESI_ASILDI: frozenset(),
    SorguDurumu.BAGLAM_CELISKISI: frozenset(),
    SorguDurumu.MODEL_ERISILEMIYOR: frozenset(),
    SorguDurumu.SORGU_PLANI_BASARISIZ: frozenset(),
    SorguDurumu.MALIYET_SINIRI_ASILDI: frozenset(),
    SorguDurumu.VERITABANINA_ERISILEMIYOR: frozenset(),
    SorguDurumu.CALISTIRMA_HATASI: frozenset({SorguDurumu.ONARIM_HAKKI_TUKENDI}),
    SorguDurumu.ONARIM_HAKKI_TUKENDI: frozenset(),
    SorguDurumu.IPTAL_EDILDI: frozenset(),
    SorguDurumu.DEMO_REFERANSI: frozenset(),
}


class GecersizDurumGecisiHatasi(ValueError):
    """İzin verilmeyen bir durum geçişi denendiğinde fırlatılır."""


def turkce_duruma_cevir(kod: str | SorguDurumu | None) -> SorguDurumu:
    """Eski İngilizce veya yeni Türkçe durum kodunu `SorguDurumu` Enum değerine dönüştürür."""
    if isinstance(kod, SorguDurumu):
        return kod
    temiz = str(kod or "").strip().upper()
    if temiz in ESKI_DURUM_ESLEME:
        return ESKI_DURUM_ESLEME[temiz]
    try:
        return SorguDurumu(temiz)
    except ValueError:
        return SorguDurumu.SORU_ALINDI


def eski_duruma_cevir(durum: str | SorguDurumu) -> str:
    """Türkçe durum kodunu eski test/kayıt sözleşmeleri için İngilizce karşılığına çevirir."""
    d = turkce_duruma_cevir(durum)
    return YENI_ESKI_ESLEME.get(d, d.value)


def durum_aciklamasi(durum: str | SorguDurumu) -> str:
    """Durum kodu için kullanıcı arayüzünde gösterilecek Türkçe açıklamayı döndürür."""
    d = turkce_duruma_cevir(durum)
    return DURUM_ACIKLAMALARI.get(d, d.value)


class SorguDurumIzleyici:
    """Tek bir sorgunun yaşam döngüsü geçişlerini denetler ve kayıt altına alır."""

    def __init__(self, sorgu_id: str, baslangic: SorguDurumu = SorguDurumu.SORU_ALINDI) -> None:
        self.sorgu_id = sorgu_id
        self.durum = baslangic
        self.gecisler: list[dict[str, Any]] = [
            {
                "onceki": None,
                "yeni": baslangic.value,
                "neden": "Sorgu yaşam döngüsü başlatıldı.",
                "zaman": datetime.now().isoformat(timespec="seconds"),
            }
        ]

    def gecis_yap(
        self,
        yeni_durum: SorguDurumu,
        *,
        neden: str = "",
        gercek_yurutme: bool = False,
    ) -> SorguDurumu:
        """Geçiş kurallarını doğrulayarak durumu günceller."""
        if yeni_durum == self.durum:
            return self.durum
        izinli = GECERLI_GECISLER.get(self.durum, frozenset())
        if yeni_durum not in izinli:
            raise GecersizDurumGecisiHatasi(
                f"Geçersiz durum geçişi: {self.durum.value} -> {yeni_durum.value}"
            )
        if yeni_durum == SorguDurumu.CEVAPLANDI and not gercek_yurutme:
            raise GecersizDurumGecisiHatasi(
                "CEVAPLANDI durumuna geçmek için gerçek yürütme sonucu zorunludur."
            )
        onceki = self.durum
        self.durum = yeni_durum
        self.gecisler.append({
            "onceki": onceki.value,
            "yeni": yeni_durum.value,
            "neden": neden or durum_aciklamasi(yeni_durum),
            "zaman": datetime.now().isoformat(timespec="seconds"),
        })
        return self.durum
