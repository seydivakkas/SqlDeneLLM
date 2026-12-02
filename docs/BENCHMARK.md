# Benchmark ve Değerlendirme Protokolü (`BENCHMARK.md`)

## 1. Deney Modları
- **E0**: Yalnızca `Qwen3.5-4B` + ham şema.
- **E1**: `Qwen3.5-4B` + 4 bileşenli RAG + Context Builder 2.0.
- **E2**: `Qwen3.5-4B` + 4 bileşenli RAG + MeMo LoRA kurumsal bellek + Context Builder 2.0.

## 2. Veri ve Doğrulama
- `benchmark/data_factory.py`: Tam ölçekte 1.000 müşteri, 250 ürün, 14.000 sipariş, 35.000 kalem (2 dağılımda 100.500 kayıt).
- `benchmark/cases.py`: 40 Gold SQL + bağımsız Python Oracle (`expected()`).
- `benchmark/scenarios_100.py`: `Q001–Q100` (80 `ANSWERED`, 8 `NEEDS_CLARIFICATION`, 8 `REJECTED`, 1 `NO_DATA`, 3 hata enjeksiyonu).
- `benchmark/robustness.py`: 12 Türkçe ifade varyantı.
