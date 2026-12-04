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
