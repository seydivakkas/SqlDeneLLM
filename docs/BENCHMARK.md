# Benchmark ve Değerlendirme Protokolü (`BENCHMARK.md`)

## 1. Deney Modları
- **E0** (Ana mod): Yalnızca `Qwen3.5-4B` + ham şema. *(Canlı LLM doğruluk sonucu bu denetimde: `ÖLÇÜLMEDİ`)*
- **E1** (Ana mod): `Qwen3.5-4B` + 4 bileşenli RAG + deterministik iş kuralları + Context Builder 2.0. *(Canlı LLM doğruluk artışı E0'a karşı: `ÖLÇÜLMEDİ`)*
- **E2** (Opsiyonel / Deneysel): `Qwen3.5-4B` + RAG + MeMo LoRA kurumsal bellek (`--include-experimental-memo` ile çalıştırılır; diskte adapter yok, `ENABLE_EXPERIMENTAL_MEMO=false` iken devre dışıdır). *(Doğruluk sonucu: `ÖLÇÜLMEDİ / DENEYSEL`)*

## 2. Veri ve Doğrulama
- `benchmark/data_factory.py`: Tam ölçekte 1.000 müşteri, 250 ürün, 14.000 sipariş, 35.000 kalem (2 dağılımda 100.500 kayıt).
- `benchmark/cases.py`: 40 Gold SQL + bağımsız Python Oracle (`expected()`).
- `benchmark/scenarios_100.py`: `Q001–Q100` (80 `ANSWERED`, 8 `NEEDS_CLARIFICATION`, 8 `REJECTED`, 1 `NO_DATA`, 3 hata enjeksiyonu).
- `benchmark/robustness.py`: 12 Türkçe ifade varyantı.
