"""FAZ 11–13 regresyon testleri: PostgreSQL yürütme, güvenli veri yükleme ve deneysel MeMo."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
import pytest

from sqldene import bellek as memory
from sqldene import calisma_zamani as runtime
from sqldene import sorgu_orkestratoru as ork
from sqldene.veri_yukleme import yukleyici as loader


def test_explain_cost_check_fail_closed_ve_maliyet_asimi():
    """FAZ 11.01: EXPLAIN hatasında fail-closed (ok=False), maliyet aşımında over_limit=True dönmelidir."""
    err_res = runtime.explain_cost_check(
        "SELECT COUNT(*) FROM lab.customers;",
        dsn="postgresql://gecersiz:gecersiz@127.0.0.1:59999/yok",
    )
    assert err_res["checked"] is False
    assert err_res["ok"] is False
    assert err_res["over_limit"] is False
    assert err_res["status"] == "SORGU_PLANI_BASARISIZ"
    assert err_res.get("error")

    class _FakeCursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql):
            self.last_sql = sql

        def fetchone(self):
            return ([{"Plan": {"Total Cost": 25000.5, "Plan Rows": 12000, "Node Type": "Seq Scan"}}],)

    class _FakeConn:
        read_only = False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return _FakeCursor()

    with patch("psycopg.connect", return_value=_FakeConn()):
        cost_res = runtime.explain_cost_check("SELECT * FROM lab.orders;", max_cost=10000.0)
    assert cost_res["checked"] is True
    assert cost_res["ok"] is False
    assert cost_res["over_limit"] is True
    assert cost_res["status"] == "MALIYET_SINIRI_ASILDI"


def test_execute_satir_kirpma_ve_onay_parmak_izi(tmp_path: Path):
    """FAZ 11.02 & 11.04: row_limit aşımında RESULT_TRUNCATED/truncated=True ve onay parmak izi doğrulaması."""
    demo_res = runtime.execute_demo_sqlite("SELECT customer_id, customer_name FROM customers ORDER BY customer_id;", row_limit=2)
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


def test_parse_uploaded_tables_tekrarli_sutun_adlarini_benzersizlestirir():
    """FAZ 12.01: Aynı isimdeki sütunlar benzersizleştirilmelidir."""
    assert loader._dedupe_columns(["Ad", "Ad", "Ad", "Tutar"]) == ["ad", "ad_2", "ad_3", "tutar"]
    csv_bytes = "Ad,Ad,Ad,Tutar\nAli,Veli,Can,100\n".encode("utf-8")
    tables = loader.parse_uploaded_tables("siparisler.csv", csv_bytes)
    df = tables["siparisler"]
    assert len(df.columns) == len(set(df.columns)) == 4


def test_load_dataframes_savepoint_fk_ve_yeni_mod_korumasi():
    """FAZ 12.03 & 12.04: Hatalı FK SAVEPOINT ile yakalanıp failed_fks'te raporlanmalı, 'yeni' mod mevcut tabloyu ezmemelidir."""
    executed_sql: list[str] = []

    class _TxCtx:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class _FakeCur:
        def __init__(self, existing_tables: set[str]):
            self.existing_tables = existing_tables
            self._last_fetchone = None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params=None):
            q_str = str(query)
            executed_sql.append(q_str)
            if "information_schema.tables" in q_str and params:
                self._last_fetchone = (1,) if params[1] in self.existing_tables else None
            elif "pg_roles" in q_str:
                self._last_fetchone = None
            elif "ADD CONSTRAINT" in q_str and "bozuk_fk" in q_str:
                raise RuntimeError("referans bütünlüğü ihlali: eşleşmeyen anahtar")
            else:
                self._last_fetchone = None

        def executemany(self, query, rows):
            executed_sql.append(f"EXECUTEMANY({len(rows)})")

        def fetchone(self):
            return self._last_fetchone

    class _FakeConn:
        def __init__(self, existing_tables: set[str]):
            self.existing_tables = existing_tables
            self.committed = False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return _FakeCur(self.existing_tables)

        def transaction(self):
            return _TxCtx()

        def commit(self):
            self.committed = True

    df_parent = pd.DataFrame({"musteri_id": [1, 2], "ad": ["A", "B"]})
    df_child = pd.DataFrame({"siparis_id": [10], "musteri_id": [99]})
    fks = [
        {"from_table": "siparisler", "from_column": "bozuk_fk", "to_table": "musteriler", "to_column": "musteri_id"},
        {"from_table": "siparisler", "from_column": "musteri_id", "to_table": "musteriler", "to_column": "musteri_id"},
    ]

    with patch("psycopg.connect", return_value=_FakeConn(set())), patch(
        "sqldene.rag_motoru.invalidate_schema_cache"
    ) as inv_mock:
        res = loader.load_dataframes_to_postgres(
            "demo_yukleme",
            {"musteriler": df_parent, "siparisler": df_child},
            approved_fks=fks,
            load_mode="yenile",
        )
    assert res["integrity_ok"] is False
    assert len(res["failed_fks"]) == 1
    assert res["failed_fks"][0]["fk"]["from_column"] == "bozuk_fk"
    assert len(res["foreign_keys"]) == 1
    assert res["load_mode"] == "yenile"
    inv_mock.assert_called_once_with("demo_yukleme")

    with patch("psycopg.connect", return_value=_FakeConn({"musteriler"})):
        with pytest.raises(ValueError, match="yeni"):
            loader.load_dataframes_to_postgres(
                "demo_yukleme",
                {"musteriler": df_parent},
                load_mode="yeni",
            )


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
