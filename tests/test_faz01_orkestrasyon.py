"""FAZ 01 regresyon testleri: Türkçe durum makinesi, merkezi orkestrasyon ve sorgu_id izlenebilirliği."""

from __future__ import annotations

from pathlib import Path
import pytest

from sqldene import calisma_zamani as runtime
from sqldene import durum_makinesi as dm
from sqldene import rag_motoru as rag
from sqldene import sorgu_gecmisi as query_hist
from sqldene import sorgu_orkestratoru as ork


def test_turkce_durum_makinesi_24_kod_ve_esleme() -> None:
    assert len(dm.SorguDurumu) == 24
    assert len(dm.DURUM_ACIKLAMALARI) == 24
    assert len(dm.ESKI_DURUM_ESLEME) == 24
    for eski, yeni in dm.ESKI_DURUM_ESLEME.items():
        assert dm.turkce_duruma_cevir(eski) == yeni
        assert dm.eski_duruma_cevir(yeni) == eski
        assert dm.durum_aciklamasi(yeni).strip()


def test_gecersiz_durum_gecisi_ve_cevaplandi_kanit_zorunlulugu() -> None:
    iz = dm.SorguDurumIzleyici("SRG-TEST01")
    with pytest.raises(dm.GecersizDurumGecisiHatasi):
        iz.gecis_yap(dm.SorguDurumu.CEVAPLANDI, gercek_yurutme=True)

    iz.gecis_yap(dm.SorguDurumu.SQL_URETILDI)
    iz.gecis_yap(dm.SorguDurumu.SQL_HAZIR)
    iz.gecis_yap(dm.SorguDurumu.CALISTIRILIYOR)
    with pytest.raises(dm.GecersizDurumGecisiHatasi):
        iz.gecis_yap(dm.SorguDurumu.CEVAPLANDI, gercek_yurutme=False)

    son = iz.gecis_yap(dm.SorguDurumu.CEVAPLANDI, gercek_yurutme=True)
    assert son == dm.SorguDurumu.CEVAPLANDI


def test_sorgu_hazirla_guvenlik_reddi_ve_cb11_engeli(monkeypatch) -> None:
    red = ork.sorgu_hazirla("Müşteri kayıtlarını sil", catalog_data=rag.catalog())
    assert red["durum"] == "REDDEDILDI"
    assert red["eski_durum"] == "REJECTED"
    assert red["sorgu_id"].startswith("SRG-")

    called = {"ask": 0}

    def _fail_ask(*args, **kwargs):
        called["ask"] += 1
        return "SELECT 1"

    def _bad_ctx(*args, **kwargs):
        return {
            "prompt": "x",
            "system_prompt": "y",
            "selected_tables": [],
            "validation": {"valid": False, "issues": ["Bağlam bütçesi aşıldı."]},
        }

    monkeypatch.setattr(rag, "retrieve", _bad_ctx)
    monkeypatch.setattr(runtime, "ask_model", _fail_ask)

    res = ork.sorgu_hazirla("Müşteri sayısını göster.", catalog_data=rag.catalog())
    assert res["durum"] == "BAGLAM_BUTCESI_ASILDI"
    assert called["ask"] == 0


def test_sorgu_hazirla_ve_yurut_tam_izlenebilirlik_ve_demo_ayrimi(tmp_path: Path, monkeypatch) -> None:
    cat = rag.catalog()
    monkeypatch.setattr(
        runtime,
        "ask_model",
        lambda *args, **kwargs: "SELECT COUNT(*) AS musteri_sayisi FROM lab.customers;",
    )
    haz = ork.sorgu_hazirla(
        "Müşteri sayısını göster.",
        catalog_data=cat,
        dsn="postgresql://user:gizli_sifre_123@localhost:55432/sqldene",
        onay_gerekli=True,
    )
    assert haz["durum"] == "ONAY_BEKLENIYOR"
    assert "gizli_sifre_123" not in haz["baglanti_kimligi"]
    assert haz["baglanti_kimligi"].startswith("PG-")
    assert haz["sema_surumu"].startswith("SCM-")

    # Düzenlenmiş geçersiz SQL engellenmeli
    gec_path = tmp_path / "gecmis.jsonl"
    bozuk = ork.sorgu_yurut(
        haz,
        onaylandi=True,
        duzenlenmis_sql="DROP TABLE lab.customers;",
        catalog_data=cat,
        gecmis_dosyasi=gec_path,
    )
    assert bozuk["durum"] == "DOGRULAMA_BASARISIZ"

    # Demo kaynağı CEVAPLANDI değil DEMO_REFERANSI olmalı
    monkeypatch.setattr(
        runtime,
        "execute",
        lambda *args, **kwargs: {
            "status": "ANSWERED",
            "columns": ["musteri_sayisi"],
            "rows": [[128]],
            "row_count": 1,
            "source": "SQLITE_DEMO",
        },
    )
    demo_sonuc = ork.sorgu_yurut(haz, onaylandi=True, catalog_data=cat, allow_demo=True, gecmis_dosyasi=gec_path)
    assert demo_sonuc["durum"] == "DEMO_REFERANSI"

    # Gerçek PostgreSQL yürütmesi CEVAPLANDI olmalı ve sorgu_id geçmişe yazılmalı
    monkeypatch.setattr(
        runtime,
        "execute",
        lambda *args, **kwargs: {
            "status": "ANSWERED",
            "columns": ["musteri_sayisi"],
            "rows": [[128]],
            "row_count": 1,
            "source": "POSTGRESQL",
        },
    )
    canli = ork.sorgu_yurut(haz, onaylandi=True, catalog_data=cat, gecmis_dosyasi=gec_path)
    assert canli["durum"] == "CEVAPLANDI"
    assert canli["eski_durum"] == "ANSWERED"

    kayitlar = query_hist.load_records(path=gec_path)
    assert any(k["sorgu_id"] == haz["sorgu_id"] and k["turkce_durum"] == "CEVAPLANDI" for k in kayitlar)
    assert all("gizli_sifre_123" not in str(k) for k in kayitlar)
