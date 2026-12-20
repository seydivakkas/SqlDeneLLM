# ADR-001: Model Seçimi, Çoklu Şema ve Güvenlik Mimarisi Güncellemesi

- **Durum**: Kabul Edildi (2026-12-03)
- **Önceki Karar**: Sabit (FROZEN) çekirdekte varsayılan model `Qwen3.5-2B` olarak tanımlanmıştı.

## Karar
1. **Varsayılan Yerel Model (`Qwen3.5-4B` + Çoklu Model Desteği)**:
   - Türkçe Text-to-SQL için varsayılan Ollama modeli **`qwen3.5:4b`** olarak güncellendi. *(Model doğruluk kıyaslamaları bu denetimde `ÖLÇÜLMEDİ`.)*
   - Ayrıca `Hati-Glint-SQL-9B-v1` (`hati-glint-sql:latest`) GGUF modeli eklenerek arayüzde dinamik model seçici ve A/B karşılaştırma paneli sunuldu (`normalize_pg_dialect` ile SQLite → PostgreSQL uyarlamalı).
2. **Gerçek Yerel E5 (`multilingual-e5-small`)**:
   - `models/multilingual-e5-small/` yerel diske kaydedildiğinde RAG-02 E5 + BM25 + RRF (`e5_local`) çalıştırır; model yoksa `trigram_demo` yedek yoluna düşer. RAG ve Bilgi Grafı (Graph RAG) katmanlarının canlı LLM doğruluk artışı henüz ölçülmemiştir (`ÖLÇÜLMEDİ`).
3. **Veri Tutarlılığı ve Senkron Benchmark**:
   - `lab` şeması 512 siparişlik `DEMO_FIXTURE` ile eşitlendi; `benchmark/run.py` ise Oracle ile birebir aynı sentetik veri kümesi üzerinde PostgreSQL veya SQLite sandbox yürütmesi yapıyor.
4. **Güvenlik, Budama ve Akıllı Yardımcılar**:
   - SQLite yedek motoru `mode=ro` URI + `PRAGMA query_only=ON` + `set_authorizer` ile sıkılaştırıldı (`ATTACH`/`DROP`/`UPDATE` engelli).
   - `router.py` (Direct / Thinking yönlendirme), `temporal.py` (göreli tarih çözümleme), `rule_linter.py` (iş kuralı denetçisi), `profiles.py` (şema başına izole sözlük/kural), `feedback.py` (👍/👎 geri bildirim döngüsü) ve `execute_sqlite_self_heal` (<=2 deneme onarım) eklendi.
   - `ContextConfig` 4096–8192 token aralığında dinamik şema budama ve sütun başına en fazla 3 örnek veri enjekte edecek şekilde güncellendi.
