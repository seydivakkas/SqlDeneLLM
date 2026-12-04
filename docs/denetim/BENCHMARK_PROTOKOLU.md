# Bilimsel Benchmark Protokolü (FAZ 15)

**Tarih:** 2026-12-04  
**Dal:** `fix/master-poc-stabilization`  
**İncelenen Modüller:** `sqldene/rag_motoru.py`, `kiyaslama/calistir.py`, `kiyaslama/rapor.py`

## 1. E0 / E1 / E2 Deney İzolasyonu

| Mod | Açıklama | İzinli Bileşenler | Kapalı Bileşenler |
|-----|----------|--------------------|-------------------|
| `E0` | Temel Model (Sadece Ham Şema) | Ham tablo/sütun şeması | RAG-01, RAG-02, RAG-03, RAG-04 (few-shot), iş kuralları, KPI, hücre eşleşmesi, MeMo (`e0_isolated=True`) |
| `E1` | Tam RAG + Bağlam Oluşturucu 2.0 | RAG-01..04 + CB 2.0 + Kurallar + KPI | MeMo adapter |
| `E2` | RAG + Deneysel MeMo Bellek | `E1` + MeMo LoRA adapter (yoksa `E2_MODUNDAN_E1_MODUNA_GECILDI` bayrağı ile E1'e düşer) | — |

## 2. Veri Sızıntısı Ayrımı ve Raporlama

- `kiyaslama/calistir.py`, `sqldene.sizinti_analizi.benchmark_sizinti_raporu()` üzerinden 40 senaryonun her birini `clean_case` (temiz / şablonu görülmemiş) veya `cakisan` (AST/soru çakışması) olarak etiketler.
- `summary.json` ve `summary.md` çıktıları genel doğruluğun yanında **Temiz (%)** (`clean_accuracy`) ve **MeMo Fallback** (`memo_fallback`) durumunu ayrı ayrı raporlar.
