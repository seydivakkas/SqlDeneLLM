"""FAZ 11–13 regresyon testleri: PostgreSQL yürütme, güvenli veri yükleme ve deneysel MeMo."""

from __future__ import annotations

from pathlib import Path

import pytest

from sqldene import bellek as memory
from sqldene import calisma_zamani as runtime
from sqldene import sorgu_orkestratoru as ork
from sqldene.veri_yukleme import yukleyici as loader


@pytest.mark.unit
def test_explain_cost_check_fail_closed():
    """FAZ 11.01: EXPLAIN hatasında fail-closed (ok=False) dönmelidir (canlı maliyet testi PG16 integration'da)."""
    v_sql1 = runtime.validate_sql("SELECT COUNT(*) FROM lab.customers;")
    err_res = runtime.explain_cost_check(
        v_sql1,
        dsn="postgresql://gecersiz:gecersiz@127.0.0.1:59999/yok",
    )
    assert err_res["checked"] is False
    assert err_res["ok"] is False
    assert err_res["over_limit"] is False
    assert err_res["status"] == "SORGU_PLANI_BASARISIZ"
    assert err_res.get("error")


def test_execute_satir_kirpma_ve_onay_parmak_izi(tmp_path: Path):
    """FAZ 11.02 & 11.04: row_limit aşımında RESULT_TRUNCATED/truncated=True ve onay parmak izi doğrulaması."""
    v_demo = runtime.validate_sql("SELECT customer_id, customer_name FROM customers ORDER BY customer_id;", dialect="sqlite")
    demo_res = runtime.execute_demo_sqlite(v_demo, row_limit=2)
    assert demo_res["truncated"] is True
    assert demo_res["row_limit"] == 2
    assert demo_res["row_count"] == 2
    assert demo_res["status"] == "RESULT_TRUNCATED"

    fp1 = ork.onay_parmak_izi("SELECT COUNT(*) FROM lab.customers;", "SRG-1", "PG-A", "SCM-1")
    fp2 = ork.onay_parmak_izi("SELECT COUNT(*) FROM lab.orders;", "SRG-1", "PG-A", "SCM-1")
    fp3 = ork.onay_parmak_izi("SELECT COUNT(*) FROM lab.customers;", "SRG-1", "PG-B", "SCM-1")
    assert fp1 != fp2
    assert fp1 != fp3

    hazirlik = {
        "sorgu_id": "SRG-TEST1",
        "durum": "ONAY_BEKLENIYOR",
        "orijinal_soru": "Kaç müşteri var?",
        "cozumlenmis_soru": "Kaç müşteri var?",
        "veri_seti": "lab",
        "baglanti_kimligi": "PG-A",
        "sema_surumu": "SCM-1",
        "uretilen_sql": "SELECT COUNT(*) FROM lab.customers;",
        "baglam": {"selected_tables": ["customers"]},
    }
    red_res = ork.sorgu_yurut(
        hazirlik,
        onaylandi=True,
        beklenen_onay_parmak_izi="0000000000000000",
        gecmis_dosyasi=tmp_path / "gecmis.jsonl",
    )
    assert red_res["durum"] == "DOGRULAMA_BASARISIZ"
    assert red_res["onay_durumu"] == "reddedildi"


@pytest.mark.unit
def test_parse_uploaded_tables_tekrarli_sutun_adlarini_benzersizlestirir():
    """FAZ 12.01: Aynı isimdeki sütunlar benzersizleştirilmelidir."""
    assert loader._dedupe_columns(["Ad", "Ad", "Ad", "Tutar"]) == ["ad", "ad_2", "ad_3", "tutar"]
    csv_bytes = "Ad,Ad,Ad,Tutar\nAli,Veli,Can,100\n".encode("utf-8")
    tables = loader.parse_uploaded_tables("siparisler.csv", csv_bytes)
    df = tables["siparisler"]
    assert len(df.columns) == len(set(df.columns)) == 4


def test_memo_deneysel_etiket_ve_erisilemiyor_durumu(tmp_path: Path):
    """FAZ 13: MeMo adapter yoksa MEMO_ERISILEMIYOR ve E2_MODUNDAN_E1_MODUNA_GECILDI dönmelidir."""
    ozet = memory.durum_ozeti(
        schema_name="lab",
        base_model_dir=tmp_path / "yok_base",
        adapter_dir=tmp_path / "yok_adapter",
    )
    assert ozet["experimental"] is True
    assert "deneysel" in ozet["architecture"].lower()
    assert ozet["ready"] is False
    assert ozet["memo_status"] == "MEMO_ERISILEMIYOR"
    assert ozet["fallback_status"] == "E2_MODUNDAN_E1_MODUNA_GECILDI"

    rec = memory.recall(
        "Ciro kuralı nedir?",
        base_model_dir=tmp_path / "yok_base",
        adapter_dir=tmp_path / "yok_adapter",
    )
    assert rec["available"] is False
    assert rec["experimental"] is True
    assert rec["memo_status"] == "MEMO_ERISILEMIYOR"
    assert rec["fallback_mode"] == "E1"
    assert rec["fallback_status"] == "E2_MODUNDAN_E1_MODUNA_GECILDI"


def test_memo_feature_flag_varsayilan_kapali_ve_agir_import_yok(monkeypatch, tmp_path: Path):
    """ENABLE_EXPERIMENTAL_MEMO=false iken ağır import yapılmamalı ve MeMo açıkça devre dışı dönmelidir."""
    import sys

    monkeypatch.delenv("ENABLE_EXPERIMENTAL_MEMO", raising=False)
    for mod_name in ("transformers", "peft", "torch"):
        assert mod_name not in sys.modules

    ozet = memory.durum_ozeti(
        schema_name="lab",
        base_model_dir=tmp_path / "yok_base",
        adapter_dir=tmp_path / "yok_adapter",
    )
    assert ozet["enabled"] is False
    assert "MeMo devre dışı" in ozet["reason"]

    rec = memory.recall(
        "Ciro kuralı nedir?",
        base_model_dir=tmp_path / "yok_base",
        adapter_dir=tmp_path / "yok_adapter",
    )
    assert rec["enabled"] is False
    assert rec["available"] is False
    assert "MeMo devre dışı" in rec["reason"]

    with pytest.raises(RuntimeError, match="ENABLE_EXPERIMENTAL_MEMO=false"):
        memory.load_base(tmp_path / "yok_base")
    with pytest.raises(RuntimeError, match="ENABLE_EXPERIMENTAL_MEMO=false"):
        memory.train(base_model_dir=tmp_path / "yok_base", adapter_dir=tmp_path / "yok_adapter")
    with pytest.raises(RuntimeError, match="ENABLE_EXPERIMENTAL_MEMO=false"):
        memory.recall_model(base_model_dir=tmp_path / "yok_base", adapter_dir=tmp_path / "yok_adapter")

    for mod_name in ("transformers", "peft", "torch"):
        assert mod_name not in sys.modules
