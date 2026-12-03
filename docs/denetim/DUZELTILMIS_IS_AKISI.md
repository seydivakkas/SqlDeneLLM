# DÜZELTİLMİŞ İŞ AKIŞI MİMARİSİ (FAZ 01 SONRASI)

## 1. Merkezi Türkçe Durum Makinesi (`sqldene/durum_makinesi.py`)

- `SorguDurumu(str, Enum)` altında 24 standart Türkçe durum kodu (`SORU_ALINDI`, `REDDEDILDI`, `NETLESTIRME_GEREKLI`, `BILGI_GETIRME_BASARISIZ`, `BAGLAM_GECERSIZ`, `BAGLAM_BUTCESI_ASILDI`, `BAGLAM_CELISKISI`, `MODEL_ERISILEMIYOR`, `SQL_URETILDI`, `DOGRULAMA_BASARISIZ`, `IS_KURALI_IHLALI`, `SORGU_PLANI_BASARISIZ`, `MALIYET_SINIRI_ASILDI`, `SQL_HAZIR`, `ONAY_BEKLENIYOR`, `CALISTIRILIYOR`, `CEVAPLANDI`, `VERI_BULUNAMADI`, `SONUC_KIRPILDI`, `VERITABANINA_ERISILEMIYOR`, `CALISTIRMA_HATASI`, `ONARIM_HAKKI_TUKENDI`, `IPTAL_EDILDI`, `DEMO_REFERANSI`) tanımlandı.
- `GECERLI_GECISLER` ve `SorguDurumIzleyici.gecis_yap(...)` ile geçersiz durum geçişleri engellendi; `CEVAPLANDI` durumuna yalnızca `CALISTIRILIYOR` üzerinden ve `gercek_yurutme=True` kanıtıyla geçilebilmesi zorunlu kılındı.
- `ESKI_DURUM_ESLEME` ve `YENI_ESKI_ESLEME` ile eski testler ve geçmiş kayıtları için çift yönlü geriye dönük uyumluluk sağlandı.

## 2. Merkezi Sorgu Orkestratörü (`sqldene/sorgu_orkestratoru.py`)

`sorgu_hazirla` → `sorgu_yurut` tekil hattı aşağıdaki sırayı zorunlu kılar:

1. `SORU_ALINDI` + benzersiz `sorgu_id` (`SRG-...`), parola içermeyen `baglanti_kimligi` (`PG-...`) ve `sema_surumu` (`SCM-...`) üretimi
2. Ham soru güvenlik denetimi (`REDDEDILDI`)
3. Takip sorusu çözümleme (`konusma_baglami.resolve_followup`)
4. Çözümlenmiş soru güvenlik ve belirsizlik denetimi (`REDDEDILDI` / `NETLESTIRME_GEREKLI`)
5. MeMo (deneysel E2) + RAG-01..04 + Context Builder 2.0 (`BILGI_GETIRME_BASARISIZ`)
6. Zorunlu CB11 bağlam doğrulama kapısı (`BAGLAM_GECERSIZ` / `BAGLAM_BUTCESI_ASILDI` / `BAGLAM_CELISKISI`)
7. Yerel Qwen SQL üretimi (`MODEL_ERISILEMIYOR` / `SQL_URETILDI`)
8. SQLGlot AST doğrulaması (`DOGRULAMA_BASARISIZ`) ve iş kuralı denetimi (`IS_KURALI_IHLALI`)
9. İsteğe bağlı PostgreSQL EXPLAIN kontrolü (`SORGU_PLANI_BASARISIZ` / `MALIYET_SINIRI_ASILDI`)
10. İnsan onayı (`ONAY_BEKLENIYOR` / `SQL_HAZIR` / `IPTAL_EDILDI`)
11. Düzenlenen SQL'in yeniden AST doğrulaması + salt okunur yürütme (`CALISTIRILIYOR`)
12. Sonuç sınıflandırma (`CEVAPLANDI`, `VERI_BULUNAMADI`, `SONUC_KIRPILDI`, `DEMO_REFERANSI`, `VERITABANINA_ERISILEMIYOR`, `CALISTIRMA_HATASI`) ve `sorgu_gecmisi.append_record` ile maskelenmiş kayıt.
