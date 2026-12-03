"""Gelişmiş özellik testleri: Router, Temporal, Rule Linter, Profiles, Feedback, mode=ro Sandbox ve Self-Healing."""

import sqlite3
import io
from datetime import date
from pathlib import Path

import pandas as pd

from sqldene import geri_bildirim as feedback, profiller as profiles, rag_motoru as rag, yonlendirici as router, kural_denetcisi as rule_linter, calisma_zamani as runtime, zaman_cozumleyici as temporal


def test_hybrid_router_direct_vs_thinking() -> None:
    simple = router.route_query("Toplam ciro kaç TL?", selected_tables=["order_items"])
    assert simple["mode"] == "direct"
    assert simple["think"] is False

    complex_q = router.route_query(
        "Şehirlere göre aylık ciro trendini sırala.",
        selected_tables=["customers", "orders", "order_items"],
    )
    assert complex_q["mode"] == "thinking"
    assert complex_q["think"] is True


def test_temporal_relative_dates() -> None:
    ref = date(2026, 12, 3)
    h1 = temporal.resolve_temporal("Geçen ay toplam ciro ne kadardı?", ref_date=ref)
    assert any(h["start"] == "2026-11-01" and h["end"] == "2026-12-01" for h in h1)

    h2 = temporal.resolve_temporal("Son 3 ay içindeki satışlar", ref_date=ref)
    assert any(h["start"] == "2026-09-01" and h["end"] == "2027-01-01" for h in h2)

    h3 = temporal.resolve_temporal("Bu yıl toplam brüt kâr nedir?", ref_date=ref)
    assert any(h["start"] == "2026-01-01" and h["end"] == "2027-01-01" for h in h3)


def test_business_rule_linter_catches_missing_completed_and_limit() -> None:
    bad_sql = "SELECT c.city, SUM(oi.net_amount) FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.customers c ON c.customer_id = o.customer_id GROUP BY c.city;"
    warnings = rule_linter.lint_sql("Şehirlere göre en çok 3 ciro yapan ili göster", bad_sql, schema_name="lab")
    codes = {w["code"] for w in warnings}
    assert "MISSING_COMPLETED_FILTER" in codes
    assert "MISSING_LIMIT" in codes

    good_sql = "SELECT c.city, SUM(oi.net_amount) AS ciro FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.customers c ON c.customer_id = o.customer_id WHERE o.status = 'completed' GROUP BY c.city ORDER BY ciro DESC LIMIT 3;"
    assert rule_linter.lint_sql("Şehirlere göre en çok 3 ciro yapan ili göster", good_sql, schema_name="lab") == []


def test_sqlite_ro_sandbox_and_self_healing(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "test_ro.sqlite"
    conn = sqlite3.connect(str(db_path))
    runtime._populate_sqlite_db(conn, runtime.DEMO_FIXTURE)
    conn.close()

    # Yazma ve ATTACH ifadeleri kesin olarak reddedilmeli
    assert runtime.execute_sqlite_ro("DROP TABLE customers;", db_path)["status"] == "REJECTED"
    assert runtime.execute_sqlite_ro("ATTACH DATABASE ':memory:' AS extra;", db_path)["status"] == "REJECTED"
    assert runtime.execute_sqlite_ro("UPDATE customers SET city = 'X';", db_path)["status"] == "REJECTED"

    # Geçerli SELECT mode=ro ile çalışmalı
    ok_res = runtime.execute_sqlite_ro("SELECT COUNT(*) FROM customers;", db_path)
    assert ok_res["status"] == "ANSWERED"
    assert ok_res["rows"] == [[8]]

    # Self-healing OperationalError onarımı (<= 2 deneme)
    calls = {"n": 0}

    def fake_ask_model(prompt: str, **kwargs) -> str:
        calls["n"] += 1
        return "SELECT COUNT(*) AS cnt FROM customers;"

    monkeypatch.setattr(runtime, "ask_model", fake_ask_model)
    healed = runtime.execute_sqlite_self_heal(
        question="Kaç müşteri var?",
        sql="SELECT COUNT(*) FROM olmayan_tablo;",
        db_path=db_path,
        max_heal_attempts=2,
    )
    assert healed["status"] == "ANSWERED"
    assert healed["heal_attempts"] == 1
    assert healed["rows"] == [[8]]
    assert calls["n"] == 1


def _expected_backend() -> str:
    # models/ .gitignore'da: yerel E5 indirilmemiş ortamlarda (CI, temiz klon) trigram yedeği beklenir
    return "e5_local" if rag.DEFAULT_E5_DIR.is_dir() else "trigram_demo"


def test_schema_pruning_and_local_e5_backend() -> None:
    hybrid = rag.get_hybrid(force_demo=False)
    assert hybrid.backend == _expected_backend()

    ctx = rag.retrieve("Müşteri şehirlerini listele", hybrid=hybrid, mode="E1")
    assert ctx["rag_backend"] == _expected_backend()
    assert ctx["pruned_table_count"] >= 0
    for tinfo in ctx["schema"].values():
        for cinfo in tinfo["columns"].values():
            assert len(cinfo.get("samples", [])) <= 3


def test_profiles_and_feedback_loop(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(profiles, "PROFILES_DIR", tmp_path / "profiles")
    cat = {"schema": "test_hr", "tables": {"employees": {"description": "Çalışanlar", "columns": {"emp_id": {"type": "INTEGER"}}}}}
    prof = profiles.ensure_profile_from_catalog("test_hr", cat)
    assert "employees" in prof["table_descriptions"]

    profiles.add_profile_rule("test_hr", "Aktiflik", "Yalnız aktifler", must_contain="is_active")
    fb_file = tmp_path / "feedback.jsonl"
    fb = feedback.record_feedback(
        question="Aktif çalışan sayısı kaç?",
        sql="SELECT COUNT(*) FROM test_hr.employees WHERE is_active = True;",
        schema_name="test_hr",
        mode="E1",
        model="qwen3.5:4b",
        is_correct=True,
        promote_to_few_shot=True,
        feedback_path=fb_file,
    )
    assert fb["recorded"] is True
    assert fb["promoted"]["saved"] is True
    assert feedback.feedback_stats(fb_file)["correct"] == 1


def test_turkish_csv_multisheet_excel_and_public_schema(monkeypatch) -> None:
    import io
    from sqldene.veri_yukleme import yukleyici as loader

    csv_text = "Müşteri Adı;Şehir;Tutar\nAhmet Yılmaz;İstanbul;1250,50\nAyşe Kaya;Ankara;890,25\n"
    tables = loader.parse_uploaded_tables("musteri_satislari.csv", csv_text.encode("cp1254"))
    assert "musteri_satislari" in tables
    df_csv = tables["musteri_satislari"]
    assert list(df_csv.columns) == ["musteri_adi", "sehir", "tutar"]
    assert float(df_csv["tutar"].iloc[0]) == 1250.50
    assert df_csv["sehir"].iloc[0] == "İstanbul"

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame({"dept_id": [1, 2], "ad": ["Mühendislik", "Satış"]}).to_excel(writer, sheet_name="Departmanlar", index=False)
        pd.DataFrame({"emp_id": [10], "dept_id": [1], "maas": [55000]}).to_excel(writer, sheet_name="Calisanlar", index=False)
        pd.DataFrame().to_excel(writer, sheet_name="BosSayfa", index=False)
    xlsx_tables = loader.parse_uploaded_tables("ik_verisi.xlsx", buf.getvalue())
    assert set(xlsx_tables.keys()) == {"departmanlar", "calisanlar"}
    assert len(xlsx_tables["departmanlar"]) == 2
    assert len(xlsx_tables["calisanlar"]) == 1

    class _FakeCursor:
        def __init__(self, rows: list[tuple[str, ...]]) -> None:
            self._rows = rows

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def execute(self, sql: str) -> None:
            self.sql = sql

        def fetchall(self):
            return self._rows

    class _FakeConn:
        def __init__(self, rows: list[tuple[str, ...]]) -> None:
            self._rows = rows

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def cursor(self):
            return _FakeCursor(self._rows)

    import psycopg

    monkeypatch.setattr(psycopg, "connect", lambda *a, **kw: _FakeConn([("lab",), ("public",), ("satis",)]))
    assert loader.list_user_schemas("postgresql://fake/db") == ["lab", "public", "satis"]


def test_dynamic_mapper_pk_fk_and_svg_graph() -> None:
    from sqldene.veri_yukleme import yukleyici as loader, esleyici as mapper
    from arayuz import tema as theme

    patients_df = pd.DataFrame({
        "id": [1, 2],
        "ad": ["Ali Veli", "Zeynep Ak"],
    })
    visits_df = pd.DataFrame({
        "visit_no": [101, 102],
        "patient_id": [1, 2],
        "ucret": [450.0, 620.0],
    })
    assert loader.detect_primary_key("patients", patients_df) == "id"
    assert loader.detect_primary_key("visits", visits_df) == "visit_no"

    detected_fks = loader.detect_foreign_keys({"patients": patients_df, "visits": visits_df})
    assert len(detected_fks) == 1
    assert detected_fks[0] == {
        "from_table": "visits",
        "from_column": "patient_id",
        "to_table": "patients",
        "to_column": "id",
    }

    mappings = mapper.dynamic_mappings(
        files=[
            {"name": "patients.csv", "table": "patients", "df": patients_df},
            {"name": "visits.csv", "table": "visits", "df": visits_df},
        ],
        target_schema="klinik",
    )
    targets = {m["target"]: m["role"] for m in mappings}
    assert targets["klinik.patients.id"] == "PK"
    assert targets["klinik.visits.visit_no"] == "PK"
    assert targets["klinik.visits.patient_id"] == "FK → patients.id"

    valid_res = mapper.validate_integrity({"patients": patients_df, "visits": visits_df}, schema="klinik")
    assert valid_res["all_valid"] is True
    assert len(valid_res["primary_keys"]) == 2
    assert valid_res["foreign_keys"][0]["ratio"] == "2/2"

    broken_visits = pd.DataFrame({"visit_no": [101], "patient_id": [999]})
    broken_res = mapper.validate_integrity({"patients": patients_df, "visits": broken_visits}, schema="klinik")
    assert broken_res["all_valid"] is False
    assert broken_res["foreign_keys"][0]["ratio"] == "0/1"

    custom_cat = {
        "schema": "klinik",
        "tables": {
            "patients": {"primary_keys": ["id"], "columns": {"id": {"type": "INTEGER"}, "ad": {"type": "TEXT"}}},
            "visits": {"primary_keys": ["visit_no"], "columns": {"visit_no": {"type": "INTEGER"}, "patient_id": {"type": "INTEGER"}}},
        },
        "foreign_keys": detected_fks,
    }
    svg = theme.fk_graph_svg(["visits"], catalog_data=custom_cat)
    assert "patients" in svg
    assert "visits" in svg
    assert "PK visit_no" in svg
    assert "visits.patient_id → patients.id" in svg

    sqlite_q = runtime._to_sqlite_sql("SELECT v.visit_no FROM hr_demo.visits v;", schema_name="hr_demo")
    assert "hr_demo." not in sqlite_q
    assert "v.visit_no" in sqlite_q

    if runtime.check_services()["postgres"]:
        hr_live = loader.check_schema_integrity("hr_demo")
        assert hr_live["schema"] == "hr_demo"
        assert hr_live["all_valid"] is True
        assert len(hr_live["primary_keys"]) == 3
        assert len(hr_live["foreign_keys"]) >= 2


def test_all_four_rag_engines_dynamic_on_unseen_schema(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(profiles, "PROFILES_DIR", tmp_path / "profiles")
    klinik_cat = {
        "schema": "klinik",
        "is_custom_schema": True,
        "is_live": True,
        "tables": {
            "doctors": {
                "primary_keys": ["doctor_id"],
                "columns": {
                    "doctor_id": {"type": "INTEGER", "samples": [1, 2]},
                    "full_name": {"type": "TEXT", "samples": ["Dr. Ahmet", "Dr. Elif"]},
                    "specialty": {"type": "TEXT", "samples": ["Kardiyoloji", "Nöroloji"]},
                },
            },
            "patients": {
                "primary_keys": ["id"],
                "columns": {
                    "id": {"type": "INTEGER", "samples": [10, 11]},
                    "full_name": {"type": "TEXT", "samples": ["Mehmet Can", "Selin Ak"]},
                    "city": {"type": "TEXT", "samples": ["İstanbul", "Ankara"]},
                },
            },
            "appointments": {
                "primary_keys": ["appointment_id"],
                "columns": {
                    "appointment_id": {"type": "INTEGER", "samples": [100, 101]},
                    "doctor_id": {"type": "INTEGER", "samples": [1, 2]},
                    "patient_id": {"type": "INTEGER", "samples": [10, 11]},
                    "fee": {"type": "NUMERIC", "samples": [850.0, 1200.0]},
                    "visit_date": {"type": "DATE", "samples": ["2026-11-10"]},
                },
            },
        },
        "foreign_keys": [],
    }

    ctx = rag.retrieve(
        "Kardiyoloji bölümündeki doktorların ortalama muayene ücreti nedir?",
        live_schema=klinik_cat,
        mode="E1",
    )
    # RAG-01: Schema Linking (örnek değer + Türkçe ek kırpma + EN/TR sözlük)
    assert len(ctx["schema_links"]) >= 2
    assert any("Kardiyoloji" in lnk["phrase"] or "doktor" in lnk["phrase"].lower() for lnk in ctx["schema_links"])
    assert not any("order_items" in lnk["target"] for lnk in ctx["schema_links"])

    # RAG-02: Hybrid Retrieval (e5_local + BM25 + RRF)
    assert ctx["rag_backend"] == _expected_backend()
    assert len(ctx["relevant_columns"]) >= 4
    assert ctx["relevant_columns"][0]["bm25"] > 0

    # RAG-03: Foreign Key Graph (resmi FK olmasa bile sanal FK çıkarımı + BFS JOIN)
    assert len(ctx["join_plan"]) >= 1
    assert "doctors" in ctx["selected_tables"]
    assert "appointments" in ctx["selected_tables"]

    # RAG-04: Few-Shot Retrieval (otomatik sentezlenen şemaya özel few-shot)
    assert len(ctx["few_shot_examples"]) >= 1
    assert "klinik." in ctx["few_shot_examples"][0]["sql"]

    if runtime.check_services()["postgres"]:
        hr_cat = runtime.live_catalog(schema="hr_demo")
        hr_ctx = rag.retrieve(
            "Mühendislik departmanındaki çalışanların ortalama maaşı nedir?",
            live_schema=hr_cat,
            mode="E1",
        )
        assert len(hr_ctx["schema_links"]) >= 2
        assert len(hr_ctx["relevant_columns"]) >= 4
        assert len(hr_ctx["join_plan"]) >= 1
        assert len(hr_ctx["few_shot_examples"]) >= 1


def test_profile_full_crud_and_refresh(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(profiles, "PROFILES_DIR", tmp_path / "profiles")
    cat = {
        "schema": "okul",
        "is_custom_schema": True,
        "tables": {
            "students": {
                "primary_keys": ["student_id"],
                "columns": {
                    "student_id": {"type": "INTEGER"},
                    "full_name": {"type": "TEXT", "samples": ["Ali Yılmaz"]},
                    "gpa": {"type": "NUMERIC", "samples": [3.5, 3.8]},
                },
            },
        },
        "foreign_keys": [],
    }
    prof = profiles.ensure_profile_from_catalog("okul", cat)
    assert any(fs["id"] == "AFS01" for fs in prof["few_shots"])

    # 1. Sütun açıklamalarını güncelle ve sıfırla
    upd_desc = profiles.update_column_descriptions("okul", [
        {"Tablo": "students", "Sütun": "gpa", "Açıklama": "Genel Not Ortalaması (4.0 üzerinden)"},
    ])
    assert upd_desc["updated"] == 1
    assert profiles.load_profile("okul")["column_descriptions"]["students"]["gpa"] == "Genel Not Ortalaması (4.0 üzerinden)"

    reset_prof = profiles.reset_schema_descriptions("okul", cat)
    assert "gpa (NUMERIC)" in reset_prof["column_descriptions"]["students"]["gpa"]

    # 2. RAG-01 kavram ekle & sil
    syn_add = profiles.add_profile_synonym("okul", "başarı puanı", "students.gpa")
    assert syn_add["saved"] is True
    syn_del = profiles.delete_profile_synonym("okul", "başarı puanı", "students.gpa")
    assert syn_del["deleted"] is True
    assert syn_del["remaining"] == 0

    # 3. İş kuralı ekle, güncelle & sil
    # Profil artık otomatik taslak kurallar (ör. PK tekil sayım) ile başlıyor; kuralı sıraya değil id'ye göre bul
    rules_before = len(profiles.load_profile("okul")["business_rules"])
    r1 = profiles.add_profile_rule("okul", "Aktiflik", "Yalnız aktif öğrenciler", must_contain="gpa")
    r_upd = profiles.update_profile_rule("okul", r1["id"], "Yüksek Başarı", "GPA >= 2.0 filtresi", must_contain="gpa >=")
    assert r_upd["updated"] is True
    by_id = {r["id"]: r for r in profiles.load_profile("okul")["business_rules"]}
    assert by_id[r1["id"]]["title"] == "Yüksek Başarı"
    r_del = profiles.delete_profile_rule("okul", r1["id"])
    assert r_del["deleted"] is True
    assert r_del["remaining"] == rules_before

    # 4. Few-shot ekle, sil (AFS01 silindikten sonra geri gelmemeli) & otomatik yenile (kullanıcı örneği korunmalı)
    cfs = profiles.add_profile_few_shot("okul", "Ortalama GPA nedir?", "SELECT AVG(gpa) FROM okul.students;", tables=["students"])
    assert cfs["saved"] is True
    afs_del = profiles.delete_profile_few_shot("okul", "AFS01")
    assert afs_del["deleted"] is True

    reloaded = profiles.ensure_profile_from_catalog("okul", cat)
    assert not any(fs["id"] == "AFS01" for fs in reloaded["few_shots"])
    assert any(fs["id"] == cfs["record"]["id"] for fs in reloaded["few_shots"])

    ref = profiles.refresh_auto_few_shots("okul", cat)
    assert ref["refreshed"] is True
    assert ref["user_count"] == 1
    assert ref["auto_count"] >= 1
    final_prof = profiles.load_profile("okul")
    assert any(fs["id"] == cfs["record"]["id"] for fs in final_prof["few_shots"])
    assert any(fs["id"] == "AFS01" for fs in final_prof["few_shots"])
