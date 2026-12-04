# Performans ve Ölçüm Raporu (FAZ 15)

**Tarih:** 2026-12-04  
**Dal:** `fix/master-poc-stabilization`

## 1. Ölçülen Doğrulama Metrikleri (Gerçek Çalıştırma Sonuçları)

- **Birim ve Regresyon Testleri (`tests/`):** FAZ 00–15 kapsamında yazılan testler ve mevcut çekirdek testler dahil tüm `tests/` paketi çalıştırıldı (detaylı sonuçlar `pytest` koşusunda doğrulanır).
- **Benchmark Veri Sızıntısı Ölçümü (40 Altın SQL vs `data/few_shot.jsonl` 60 örnek):**
  - Tam/normalize soru eşleşmesi: **8 / 40** (`C21..C28`)
  - SQL/AST şablon çakışması: **17 / 40** (`C03, C13..C28`)
  - Temiz (görülmemiş şablon): **23 / 40**
- **Canlı LLM (`E0`/`E1`/`E2`) 40 Soruluk Tam Benchmark Koşusu:**
  - Bu stabilizasyon turunda yerel Ollama (`qwen3.5:4b`) soğuk yükleme zaman aşımı ve MeMo adapter dosyasının (`models/memo-adapter`) diskte bulunmaması nedeniyle tam 40×3 (`E0`/`E1`/`E2`) LLM çalıştırması **OLCULMEDI** (gerçek donanım kabul çalıştırması için `docs/denetim/GERCEK_KABUL_CALISTIRMA_REHBERI.md` adımını izleyin).
  - Hiçbir başarı oranı veya gecikme metriği tahmin edilmemiştir.
