# GÜVENLİK DENETİMİ RAPORU (FAZ 02 — G3)

## 1. İncelenen Güvenlik Alanları ve Yapılan Düzeltmeler

| Kimlik | Önem | Dosya / Fonksiyon | Kök Neden | Düzeltme |
|---|---|---|---|---|
| SEC-01 | Kritik | `sqldene/calisma_zamani.py` (`normalize_pg_dialect`) | `sqlglot.parse_one()` çoklu ifade içeren SQL'i tek ifadeye indirgeyebiliyordu. | `sqlglot.parse()` kullanılarak `len(stmts) != 1` durumunda ham SQL olduğu gibi bırakıldı; `validate()` çoklu ifadeyi reddeder. |
| SEC-02 | Kritik | `sqldene/calisma_zamani.py` (`validate`) | Yalnızca kara listeye (`FORBIDDEN_FUNCTIONS`) bakılıyordu; bilinmeyen UDF'ler geçebiliyordu. | `_DANGEROUS_FUNC_PREFIXES` (`pg_`, `lo_`, `dblink`, `query_to_` vb.) ve `ALLOWED_PG_FUNCTIONS` ile `exp.Anonymous` düğümlerinde fail-closed izin politikası eklendi. |
| SEC-03 | Yüksek | `sqldene/hassas_veri.py` & `calisma_zamani.py` | Hassas sütun politikası yalnızca hücre aramasındaydı; `SELECT password_hash` veya `SELECT *` AST'de engellenmiyordu. | Merkezi `hassas_veri.py` modülü (`is_sensitive_column`, `table_sensitive_columns`, `mask_result_rows`) eklendi; `validate()` hassas sütun ve hassas tabloda `SELECT *` kullanımını reddeder. |
| SEC-04 | Yüksek | `sqldene/calisma_zamani.py` (`validate`) | Şema önekli tablolar (`hr_demo.kayitlar` vs `lab.kayitlar`) aynı ada sahipse alias haritasında çakışabiliyordu. | Açık şema belirtildiğinde yalnızca `(eff_schema, t_name) in allowed_tables_fq` kabul edilir ve `alias_map` tam nitelikli anahtara bağlanır. |
| SEC-05 | Yüksek | `sqldene/calisma_zamani.py` (`inspect_question`, `generate_checked`) | `gate_result` bağlandığı soru ve şema kapsamını doğrulamıyordu. | `_gate_signature(question, catalog_data)` eklendi; farklı soru/şema için eski `OK` kapısı tekrar kullanılamaz ve sahte `OK` güvenlik kapısını atlayamaz. |

## 2. Doğrulama Kanıtı

- Regresyon test dosyası: `tests/test_faz02_guvenlik.py` (5 test) + `tests/test_akis_dogrulugu.py` güvenlik testleri + `tests/test_validation.py`.
- **G3 Kabul Kapısı**: Yetkisiz SQL, bilinmeyen UDF, hassas sütun, hassas tabloda `SELECT *`, yetkisiz şema ve sahte `gate_result` girişimleri %100 reddedilmektedir.
