# BENCHMARK VERİ SIZINTISI RAPORU (FAZ 07 — F07.02)

## 1. Bağımsız AST Şablon ve Soru Sızıntısı Analizi

- **Analiz aracı**: `sqldene/sizinti_analizi.py` (`sql_sablon_parmak_izi`, `benchmark_sizinti_raporu`)
- **Karşılaştırılan kümeler**: `kiyaslama/senaryolar_40.py` (`40` Gold SQL benchmark sorusu) vs `data/few_shot.jsonl` (`60` Few-Shot örneği)

| Ölçüt | Sayı / Payda | Oran | Etkilenen Soru Kimlikleri |
|---|---:|---:|---|
| Birebir soru eşleşmesi | **8 / 40** | %20.0 | `C21, C22, C23, C24, C25, C26, C27, C28` |
| Normalize Türkçe soru eşleşmesi | **8 / 40** | %20.0 | `C21, C22, C23, C24, C25, C26, C27, C28` |
| Birebir SQL eşleşmesi | **17 / 40** | %42.5 | `C03, C13..C28` |
| AST şablon parmak izi örtüşmesi | **17 / 40** | %42.5 | `C03, C13..C28` |
| Şablon örtüşmesiz temiz alt küme | **23 / 40** | %57.5 | `C01, C02, C04..C12, C29..C40` |

## 2. Alınan Önlemler (F07.03)

1. `rag_motoru.retrieve()` içinde birebir aynı soru (`q_norm`) RAG-04 havuzundan çıkarılmaktadır; ancak şablon düzeyinde örtüşen **17 / 40** soru nedeniyle benchmark değerlendirmeleri bundan sonra **tüm 40 soru** ve **23 temiz soru** alt kümesi için ayrı ayrı raporlanacaktır.
2. Kullanıcı geri bildirimi (`geri_bildirim.record_feedback`) artık Git'te izlenen `data/few_shot.jsonl` dosyasına doğrudan yazmaz; izole şema profiline `ONERILDI` aşamasında kaydeder.
