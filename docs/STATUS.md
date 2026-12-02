# SqlDeneLLM — Geliştirme Durumu (`STATUS.md`)

- **Mimari Durumu**: Güncellenmiş Çekirdek ([ADR-001](ADR_001_MODEL_AND_ARCHITECTURE.md): varsayılan `Qwen3.5-4B` + seçilebilir `hati-glint-sql:latest` + `PostgreSQL 16` + `multilingual-e5-small` RAG + önbellekli MeMo).
- **Veritabanı Şemaları**: Çoklu şema destekli (`lab` 4 tablo/512 sipariş + `hr_demo` İK şeması + CSV/Excel yükleyici).
- **Arayüz**: 16 sayfalı birleşik Streamlit TRSQL Studio (`width="stretch"` uyumlu).
- **Sorgu Politikası**: SQLGlot + SQLite `mode=ro` sandbox, iş kuralı denetçisi, hibrit Direct/Thinking yönlendirici, göreli tarih çözümleyici ve tam manuel onaylı çalıştırma.
