# Test İzlenebilirlik Matrisi (FAZ 00–17)

**Tarih:** 2026-12-04  
**Dal:** `fix/master-poc-stabilization`

| Faz | Konu | Test Dosyası | Doğrulanan Ana Kriterler |
|---|---|---|---|
| FAZ 00 | Yama ve Taban Doğrulama | `tests/test_akis_dogrulugu.py`, `tests/test_validation.py`, `tests/test_advanced_features.py`, `tests/test_full_protocol.py`, `tests/test_memory_data.py` | 62 taban test, yama sonrası SQLite/PG ayrımı ve doğrulayıcı |
| FAZ 01 | Orkestrasyon & Durum Makinesi | `tests/test_faz01_orkestrasyon.py` (4 test) | 24 Türkçe durum, geçersiz geçiş engeli, `sorgu_hazirla` / `sorgu_yurut`, maskeli geçmiş |
| FAZ 02 | SQL Güvenlik & İzolasyon | `tests/test_faz02_guvenlik.py` (5 test) | Çoklu ifade, tehlikeli UDF, hassas sütun / `SELECT alias.*`, şema izolasyonu, kapı imzası |
| FAZ 03 | Türkçe Soru & Takip & Zaman | `tests/test_faz03_soru_anlama.py` (9 test) | Sabit sözlük yok, 9 bileşenli niyet analizi, 3 turlu bağlam sıfırlama, takvim/kayan pencere |
| FAZ 04–07 | RAG-01..04 & Veri Sızıntısı | `tests/test_faz04_07_rag.py` (5 test) | Şema kimliği, sınırlı önbellek, E5/trigram ayrımı, KPI `graph_expand`, AST sızıntısı, `ONERILDI` |
| FAZ 08–10 | CB 2.0, İş Kuralları & Onarım | `tests/test_faz08_10_baglam_kural_onarim.py` (4 test) | CB07/CB11 kapısı, akıllı budama, prompt injection temizliği, AST kural denetimi, <=2 onarım |
| FAZ 11–13 | Yürütme, Yükleme & MeMo | `tests/test_faz11_13_yurutme_yukleme_memo.py` (5 test) | Fail-closed EXPLAIN, satır kırpma, onay parmak izi, sütun tekilleştirme, SAVEPOINT FK, MeMo fallback |
| FAZ 14–15 | Arayüz, Sonuç Zekâsı & Benchmark | `tests/test_faz14_15_arayuz_benchmark.py` (3 test), `ui_tests/test_ui.py` (`test_pages_registry_has_16_pages`) | ID harici KPI, XML kaçışlı PDF, oturum izolasyonu, Türkçe etiket, E0 izolasyon, temiz/fallback raporu |
