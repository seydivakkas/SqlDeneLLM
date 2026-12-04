# Veri Yükleme Denetim Raporu (FAZ 12)

**Tarih:** 2026-12-04  
**Dal:** `fix/master-poc-stabilization`  
**İncelenen Modül:** `sqldene/veri_yukleme/yukleyici.py`

## 1. Tespit Edilen Eksikler ve Yapılan Düzeltmeler

| Kod | Sorun | Çözüm | Durum |
|-----|-------|-------|-------|
| F12.01 | Aynı ada sahip sütunlar (`Ad`, `Ad`) temizleme sonrası çakışıp sessiz veri kaybına yol açabiliyordu. | `_dedupe_columns()` eklendi; yinelenen sütunlar `ad`, `ad_2`, `ad_3` biçiminde benzersizleştirildi ve tüm CSV/TSV/XLSX/JSON dallarına bağlandı. | ÇÖZÜLDÜ |
| F12.02 | `ALLOWED_PG_TYPES` dışındaki tipler kontrol edilmeliydi. | Mevcut `validate_pg_type()` beyaz listesi korundu ve her sütun için zorunlu tutuldu. | DOĞRULANDI |
| F12.03 | Yükleme sırasında mevcut tabloyu koruma/ekleme seçenekleri eksikti. | `load_dataframes_to_postgres(..., load_mode="yenile" \| "yeni" \| "ekle")` eklendi; `"yeni"` modda var olan tablo üzerine yazım `ValueError` ile engellenip işlem geri alınır. | ÇÖZÜLDÜ |
| F12.04 | FK kısıtı eklenirken `except Exception: pass` hatayı gizliyor ve PostgreSQL transaction durumunu bozabiliyordu. | Her `ALTER TABLE ... ADD CONSTRAINT ... FOREIGN KEY` çağrısı `with conn.transaction():` (SAVEPOINT) içine alındı; başarısız olanlar `failed_fks` listesine kaydedilip `integrity_ok` döndürüldü. | ÇÖZÜLDÜ |
| F12.05 | Yükleme sonrası eski şema önbelleği RAG motorunda kalabiliyordu. | `conn.commit()` sonrasında `rag_motoru.invalidate_schema_cache(safe_schema)` çağrısı eklendi. | ÇÖZÜLDÜ |

## 2. Doğrulama

- `tests/test_faz11_13_yurutme_yukleme_memo.py::test_parse_uploaded_tables_tekrarli_sutun_adlarini_benzersizlestirir`
- `tests/test_faz11_13_yurutme_yukleme_memo.py::test_load_dataframes_savepoint_fk_ve_yeni_mod_korumasi`
