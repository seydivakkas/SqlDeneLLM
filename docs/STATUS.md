# SqlDeneLLM — Geliştirme Durumu (`STATUS.md`)

- **Mimari Durumu**: Stabilize Edilmiş Çekirdek ([ADR-001](ADR_001_MODEL_AND_ARCHITECTURE.md): varsayılan `Qwen3.5-4B` + seçilebilir yerel Ollama modelleri + `PostgreSQL 16` + RAG/deterministik iş kuralları + Context Builder 2.0). Deneysel MeMo modülü varsayılan kapalıdır (`ENABLE_EXPERIMENTAL_MEMO=false`); RAG, Graph RAG ve MeMo doğruluk katkıları **ölçülmedi / deneysel**.
- **Merkezi Orkestrasyon & Güvenlik**: `sqldene/sorgu_orkestratoru.py`, 24 durumlu Türkçe durum makinesi (`sqldene/durum_makinesi.py`), merkezi hassas veri politikası (`sqldene/hassas_veri.py`), SQLGlot AST doğrulaması, fail-closed `EXPLAIN` maliyet kapısı ve onay parmak izi (`onay_parmak_izi`) devrededir.
- **Veritabanı Şemaları**: Çoklu şema destekli (`lab` 4 tablo/512 sipariş + `hr_demo` İK şeması + SAVEPOINT destekli güvenli CSV/TSV/Excel/JSON yükleyici).
- **Arayüz**: 16 sayfalı birleşik Streamlit TRSQL Studio (`uygulama.py`, `arayuz/sayfalar.py`) ve şema/DSN/model değişiminde otomatik oturum izolasyonu (`sync_session_isolation`).
- **Denetim ve PoC Kabulü**: FAZ 00–17 denetim raporları `docs/denetim/` altında tutulur; güncel PoC değerlendirmesi için [NIHAI_POC_KABUL_RAPORU.md](denetim/NIHAI_POC_KABUL_RAPORU.md) dosyasına bakın.
