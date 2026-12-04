# Hata Kayıtları ve Bilinen Sınırlamalar (FAZ 00–17)

**Tarih:** 2026-12-04  
**Dal:** `fix/master-poc-stabilization`

## 1. Giderilen Kritik Hatalar

| Kayıt | Modül | Tespit Edilen Sorun | Uygulanan Çözüm |
|---|---|---|---|
| H-01 | `sqldene/calisma_zamani.py` | `explain_cost_check` hata durumunda `ok: True` (fail-open) dönüyordu. | Fail-closed (`ok: False`, `status: "SORGU_PLANI_BASARISIZ"`) yapıldı. |
| H-02 | `sqldene/calisma_zamani.py` | `SELECT alias.*` ile hassas sütun içeren tablolardan sızıntı yapılabiliyordu. | `table_raw_map` tam şema+tablo anahtarıyla genişletildi ve `SELECT *`/`alias.*` engellendi. |
| H-03 | `sqldene/calisma_zamani.py` | `normalize_pg_dialect` çoklu ifadeleri sessizce ilk ifadeye indirgeyebiliyordu. | `sqlglot.parse` ile çoklu ifade korunup `validate()` tarafından reddedildi. |
| H-04 | `sqldene/soru_anlama/kural_kapisi.py` | Sabit kodlanmış `bilinen_belirsiz` benchmark sözlüğü bulunuyordu. | Sözlük kaldırıldı; genel Türkçe kural ve kelime sınırı (`\b`) analizi getirildi. |
| H-05 | `sqldene/veri_yukleme/yukleyici.py` | FK kısıtı hatası `except Exception: pass` ile yutuluyordu. | Her FK `with conn.transaction():` (SAVEPOINT) içine alınıp `failed_fks` listesine yazıldı. |
| H-06 | `sqldene/calisma_zamani.py` | Windows'ta `execute_demo_sqlite` `fetchmany(limit + 1)` sonrası cursor açık kalıp `PermissionError` veriyordu. | `try/finally: cur.close()` eklendi. |
| H-07 | `sqldene/sonuc_zekasi.py` | SQL içinde `<`, `>`, `&` karakterleri ReportLab `Paragraph` XML ayrıştırıcısını bozabiliyordu. | `xml.sax.saxutils.escape` uygulandı. |
| H-08 | `sqldene/rag_motoru.py` | `E0` modunda RAG bileşenleri tamamen izole edilmemişti. | `mode == "E0"` için katı izolasyon (`e0_isolated=True`) eklendi. |
| H-09 | `sqldene/calisma_zamani.py` | Bazı Ollama modellerinde `think` alanı HTTP 400 döndürüyordu. | `ask_model` içinde HTTP 400 + `"think"` için otomatik geri dönüş denemesi eklendi. |

## 2. Açık Kalan Bilinen Sınırlamalar

| Kayıt | Durum | Açıklama |
|---|---|---|
| S-01 | AÇIK | `ui_tests/test_ui.py::test_streamlit_app_renders_without_exception` Windows ortamında `AppTest` 15s zaman aşımına takılabiliyor (`test_pages_registry_has_16_pages` geçmektedir). |
| S-02 | OLCULMEDI | Canlı Ollama (`qwen3.5:4b`) ile 40×3 (`E0`/`E1`/`E2`) tam benchmark koşusu ve MeMo LoRA (`models/memo-adapter`) eğitimi bu ortamda çalıştırılmamıştır. |
