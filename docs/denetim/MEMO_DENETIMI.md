# Deneysel MeMo Bellek Denetim Raporu (FAZ 13)

**Tarih:** 2026-12-04  
**Dal:** `fix/master-poc-stabilization`  
**İncelenen Modüller:** `sqldene/bellek.py`, `sqldene/sorgu_orkestratoru.py`

## 1. Gerçekçi Konumlandırma (F13.01)

`sqldene/bellek.py` modülü, makale anlamında tam yeniden üretilmiş özgün MeMo sistemi değil; **Qwen3.5-4B üzerine kurulu deneysel "MeMo esinli LoRA tabanlı kurumsal bellek" katmanıdır**. Modül ve `load_base()` docstring'indeki hatalı `Qwen3.5-2B` ifadesi `Qwen3.5-4B` olarak düzeltildi.

## 2. Geri Dönüş ve Şeffaflık (F13.03 & F13.04)

- `durum_ozeti()` fonksiyonu temel model (`models/qwen3.5-4b-hf`) ve şemaya özel adapter (`models/memo-adapters/<sema>` veya `models/memo-adapter`) varlığını açıkça raporlar.
- Adapter veya temel model mevcut değilken `recall()` sessizce normal `E2` cevabı gibi davranmaz; şu alanları döndürür:
  - `"available": False`
  - `"experimental": True`
  - `"memo_status": "MEMO_ERISILEMIYOR"`
  - `"fallback_mode": "E1"`
  - `"fallback_status": "E2_MODUNDAN_E1_MODUNA_GECILDI"`
- `sorgu_orkestratoru.py` içinde `mode == "E2"` iken adapter bulunamadığında `memo_durumu = "MEMO_ERISILEMIYOR"` ve `memo_fallback = "E2_MODUNDAN_E1_MODUNA_GECILDI"` kaydedilir.

## 3. Doğrulama

- `tests/test_faz11_13_yurutme_yukleme_memo.py::test_memo_deneysel_etiket_ve_erisilemiyor_durumu`
- `tests/test_faz11_13_yurutme_yukleme_memo.py::test_memo_feature_flag_varsayilan_kapali_ve_agir_import_yok`

## 4. Özellik Bayrağı İzolasyonu (`ENABLE_EXPERIMENTAL_MEMO=false`)

- `sqldene/yapilandirma.py` → `is_experimental_memo_enabled()` varsayılan olarak `False` döner.
- `load_base()`, `train()` ve `recall_model()` fonksiyonları bayrak kapalıyken `torch`, `transformers` veya `peft` import etmeden açık bir `RuntimeError` fırlatır.
- `11 · İş Kuralları ve Context Builder 2.0` sayfasında üretim yolu deterministik JSON profil iş kuralları/KPI'ları olarak gösterilir; MeMo kapalı deneysel uyarı paneline alınmıştır.
- `kiyaslama/calistir.py` varsayılan olarak yalnızca `("E0", "E1")` modlarını çalıştırır; `E2` yalnızca `--include-experimental-memo` bayrağıyla opsiyonel/deneysel olarak açılır.
- MeMo, RAG ve Graph RAG'ın canlı LLM üzerindeki doğruluk katkısı henüz **ölçülmemiştir (`ÖLÇÜLMEDİ / DENEYSEL`)**.
