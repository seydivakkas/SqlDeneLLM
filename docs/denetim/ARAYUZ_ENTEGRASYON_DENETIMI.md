# Arayüz Entegrasyonu ve Sonuç Zekâsı Denetim Raporu (FAZ 14)

**Tarih:** 2026-12-04  
**Dal:** `fix/master-poc-stabilization`  
**İncelenen Modüller:** `uygulama.py`, `arayuz/sayfalar.py`, `sqldene/sonuc_zekasi.py`

## 1. 16 Sayfa Yapısı ve Oturum İzolasyonu

- `arayuz/sayfalar.py` içindeki 16 sayfalık kayıt (`PAGES`) doğrulandı (`test_pages_registry_has_16_pages`).
- `sync_session_isolation(state)` eklendi ve `uygulama.py` kenar çubuğu (sidebar) seçimlerinin hemen arkasına bağlandı:
  - `active_schema` veya `active_dsn` değiştiğinde bekleyen SQL, bağlam, onay kapısı, son sorgu sonucu ve 3 turlu konuşma geçmişi sıfırlanır (`scope_reset=True`).
  - Yalnızca `active_model` değiştiğinde bekleyen SQL, bağlam ve SQL açıklaması sıfırlanır; konuşma geçmişi korunur (`model_reset=True`).
- `turkce_durum_etiketi()` ile eski (`ANSWERED`, `REJECTED` vb.) ve yeni (`CEVAPLANDI`, `REDDEDILDI` vb.) durum kodları merkezi Türkçe durum makinesine bağlandı.

## 2. Sonuç Zekâsı ve PDF Güvenliği (`sqldene/sonuc_zekasi.py`)

- `analyze_results()` artık ID benzeri sütunları (`id`, `*_id`, `*_no`, `*_kod`) başka sayısal metrik varsa KPI toplam/ortalama özetine katmaz.
- `truncated=True` veya `row_count >= row_limit` durumunda kırpma uyarısı, `DEMO_FIXTURE_RO` / `SQLITE_DEMO` kaynağında ise açık demo uyarısı eklenir; çıktıya `data_grounded=True`, `source`, `truncated` alanları dahil edilir.
- `export_pdf_report()` içinde ReportLab `Paragraph` XML ayrıştırıcısının `<`, `>`, `&` içeren SQL/soru metinlerinde hata vermemesi için `xml.sax.saxutils.escape` uygulandı.
