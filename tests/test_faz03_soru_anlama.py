"""FAZ 03 regresyon testleri: genel Türkçe niyet/belirsizlik, takip bağlamı ve göreli tarih çözümleme."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from sqldene import calisma_zamani as runtime
from sqldene import konusma_baglami as conv_ctx
from sqldene import rag_motoru as rag
from sqldene import zaman_cozumleyici as temporal
from sqldene.soru_anlama import kural_kapisi


def test_kural_kapisi_has_no_hardcoded_benchmark_dictionary() -> None:
    src = Path("sqldene/soru_anlama/kural_kapisi.py").read_text(encoding="utf-8")
    assert "bilinen_belirsiz" not in src
    assert "bana son donem performansini goster" not in src

    cat = rag.catalog()
    for clear_q in ("Ürünleri listele", "Siparişleri göster", "Müşteri sayısı?"):
        assert kural_kapisi.incele(clear_q, katalog=cat)["karar"] == "CLEAR"

    for amb_q in ("En iyi müşteri kim?", "Satışları göster", "En çok satan hangisi?", "Kârlılık oranını göster"):
        assert kural_kapisi.incele(amb_q, katalog=cat)["karar"] == "AMBIGUOUS"


def test_turkce_niyet_analizi_bilesenleri() -> None:
    cat = rag.catalog()
    analiz = kural_kapisi.niyet_analizi(
        "Şehirlere göre tamamlanan siparişlerin toplam cirosunu azalan sırada ilk 5 sonucu göster.",
        katalog=cat,
    )
    assert "orders" in analiz["varliklar"]
    assert "toplam" in analiz["metrikler"]
    assert "tamamlanan" in analiz["filtreler"]
    assert analiz["siralama"] == "azalan"
    assert analiz["gruplama"] is True
    assert analiz["ilk_n"] == 5


@pytest.mark.parametrize(
    ("soru", "beklenen_takip"),
    [
        ("Peki geçen ay?", True),
        ("Sadece Trabzon olanlar.", True),
        ("İlk beşini göster.", True),
        ("Azalan sırala.", True),
        ("Müşteri sayısı?", False),
        ("Ürünleri listele.", False),
    ],
)
def test_takip_sorulari_ve_baglam_sifirlama(soru: str, beklenen_takip: bool) -> None:
    cat = rag.catalog()
    turlar = [
        conv_ctx.make_turn_record(
            "Şehirlere göre ciro",
            "Şehirlere göre tamamlanan sipariş cirosu",
            "SELECT c.city, SUM(oi.net_amount) FROM lab.orders o JOIN lab.customers c ON c.customer_id = o.customer_id GROUP BY c.city;",
            {"datasets": ["lab"], "tables": ["lab.orders", "lab.customers"]},
            connection_id="PG-111",
        )
    ]
    assert conv_ctx.is_followup_question(soru, turlar, catalog_data=cat) is beklenen_takip

    # Başarısız, reddedilmiş, demo veya onaysız turlar belleğe eklenmemeli
    red_turn = conv_ctx.make_turn_record("sil", "sil", "SELECT 1", {"datasets": ["lab"]}, status="REDDEDILDI", approval_status="reddedildi")
    demo_turn = conv_ctx.make_turn_record("say", "say", "SELECT 1", {"datasets": ["lab"]}, status="DEMO_REFERANSI", demo_reference=True)
    assert len(conv_ctx.append_turn(turlar, red_turn)) == 1
    assert len(conv_ctx.append_turn(turlar, demo_turn)) == 1

    # Şema veya bağlantı değiştiğinde konuşma bağlamı sıfırlanmalı
    assert conv_ctx.reset_context_if_changed(turlar, active_schema="hr_demo") == []
    assert conv_ctx.reset_context_if_changed(turlar, connection_id="PG-999") == []

    # En fazla 3 başarılı tur saklanmalı
    acc = list(turlar)
    for idx in range(5):
        t = conv_ctx.make_turn_record(f"S{idx}", f"S{idx}", "SELECT 1", {"datasets": ["lab"]}, connection_id="PG-111")
        acc = conv_ctx.append_turn(acc, t, active_schema="lab", connection_id="PG-111")
    assert len(acc) == 3


def test_zaman_cozumleyici_takvim_kayan_pencere_ve_uc_durumlar() -> None:
    # 1. Yıl geçişi (2026-01-01)
    h_yil = temporal.resolve_temporal("Geçen ay, geçen yıl ve bu hafta", ref_date=date(2026, 1, 1))
    by_exp = {h["expression"]: h for h in h_yil}
    assert by_exp["geçen ay"]["start"] == "2025-12-01" and by_exp["geçen ay"]["end"] == "2026-01-01"
    assert by_exp["geçen ay"]["period_kind"] == "takvim"
    assert by_exp["geçen yıl"]["start"] == "2025-01-01" and by_exp["geçen yıl"]["end"] == "2026-01-01"
    assert by_exp["bu hafta"]["start"] == "2025-12-29" and by_exp["bu hafta"]["end"] == "2026-01-05"

    # 2. Artık yıl (2024-03-01 -> geçen ay Şubat 29 gün)
    h_artik = temporal.resolve_temporal("Geçen ay ve dün", ref_date=date(2024, 3, 1))
    by_art = {h["expression"]: h for h in h_artik}
    assert by_art["geçen ay"]["start"] == "2024-02-01" and by_art["geçen ay"]["end"] == "2024-03-01"
    assert by_art["dün"]["start"] == "2024-02-29" and by_art["dün"]["end"] == "2024-03-01"

    # 3. Ay sonu ve kayan pencere (son 7 gün / son 30 gün vs bu ay)
    h_kayan = temporal.resolve_temporal("Son 7 gün, son 30 gün, bugün ve geçen hafta", ref_date=date(2026, 3, 31))
    by_kay = {h["expression"]: h for h in h_kayan}
    assert by_kay["son 7 gün"]["period_kind"] == "kayan_pencere"
    assert by_kay["son 7 gün"]["start"] == "2026-03-25" and by_kay["son 7 gün"]["end"] == "2026-04-01"
    assert by_kay["son 30 gün"]["start"] == "2026-03-02" and by_kay["son 30 gün"]["end"] == "2026-04-01"
    assert by_kay["geçen hafta"]["period_kind"] == "takvim"
    assert by_kay["geçen hafta"]["start"] == "2026-03-23" and by_kay["geçen hafta"]["end"] == "2026-03-30"


def test_onceki_konusma_varken_bagimsiz_belirsiz_soru_ve_dinamik_secenekler():
    """Önceki başarılı tur varken bağımsız 'En iyi müşteriler kimler?' yine netleştirme istemeli ve dinamik seçenek üretmelidir."""
    cat = runtime.live_catalog()
    turns = [{"original_question": "2026-04 döneminde ciroya göre ilk 4 müşteriyi göster.", "sql": "SELECT 1;", "status": "CEVAPLANDI"}]
    f_res = conv_ctx.resolve_followup("En iyi müşteriler kimler?", turns, catalog_data=cat)
    assert f_res["is_followup"] is False

    gate = runtime.inspect_question(
        f_res["resolved_question"],
        catalog_data=cat,
        use_llm_fallback=False,
        has_followup_context=f_res["is_followup"],
        konusma_turlari=turns if f_res["is_followup"] else [],
    )
    assert gate["status"] == "NEEDS_CLARIFICATION"
    assert gate["kategori"] == "metrik"
    assert "customers" in gate["reason"]
    opts = gate["clarification_options"]
    assert any("net_amount" in o for o in opts)
    assert "kayıt sayısına göre" in opts

    ozel_cat = {
        "schema": "hastane",
        "tables": {
            "hastalar": {"columns": {"hasta_id": {"type": "INTEGER"}, "ad": {"type": "TEXT"}}},
            "faturalar": {"columns": {"fatura_id": {"type": "INTEGER"}, "hasta_id": {"type": "INTEGER"}, "fatura_tutari": {"type": "NUMERIC"}}},
        },
        "foreign_keys": [{"from_table": "faturalar", "from_column": "hasta_id", "to_table": "hastalar", "to_column": "hasta_id"}],
        "kpis": [],
        "business_rules": [],
    }
    ozel_gate = runtime.inspect_question("En iyi hastalar kimler?", catalog_data=ozel_cat, use_llm_fallback=False)
    assert ozel_gate["status"] == "NEEDS_CLARIFICATION"
    assert "hastalar" in ozel_gate["reason"]
    assert any("fatura_tutari" in o for o in ozel_gate["clarification_options"])
