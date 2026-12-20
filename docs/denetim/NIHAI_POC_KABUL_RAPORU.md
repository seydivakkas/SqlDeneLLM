# Nihai PoC Kabul Raporu (FAZ 17)

**Tarih:** 2026-12-04  
**Dal:** `fix/master-poc-stabilization`  
**Nihai Karar:** **`KOSULLU_KABUL`**

## 1. Kabul Kapıları (G0–G7) Değerlendirmesi

| Kapı | Kapsam | Karar | Kanıt |
|---|---|---|---|
| G0 | Depo, dal ve yama doğrulaması | **GECTI** | `fix/master-poc-stabilization` dalı, `YAMA_DOGRULAMA.md` |
| G1 | Merkezi orkestrasyon ve Türkçe durum makinesi | **GECTI** | `tests/test_faz01_orkestrasyon.py` (4/4), `durum_makinesi.py`, `sorgu_orkestratoru.py` |
| G2 | 4 bileşenli RAG, yaşam döngüsü ve veri sızıntısı denetimi | **GECTI** | `tests/test_faz04_07_rag.py` (5/5), `23/40` temiz / `17/40` çakışan sızıntı ölçümü |
| G3 | SQL doğrulama, hassas veri, UDF ve çapraz şema güvenliği | **GECTI** | `tests/test_faz02_guvenlik.py` (5/5), `GUVENLIK_DENETIMI.md` |
| G4 | Context Builder 2.0, AST iş kuralları ve <=2 SQL onarımı | **GECTI** | `tests/test_faz08_10_baglam_kural_onarim.py` (4/4) |
| G5 | Fail-closed EXPLAIN, satır kırpma, SAVEPOINT FK yükleme | **GECTI** | `tests/test_faz11_13_yurutme_yukleme_memo.py` (5/5) |
| G6 | Sonuç zekâsı, 16 sayfa kaydı ve oturum izolasyonu | **KOSULLU_GECTI** | `tests/test_faz14_15_arayuz_benchmark.py` (3/3), `test_pages_registry_has_16_pages` (1/1); `AppTest` 15s timeout açık |
| G7 | Canlı Ollama (`qwen3.5:4b`) 40×3 (`E0`/`E1`/`E2`) tam benchmark | **BEKLEMEDE (OLCULMEDI)** | Bu oturumda yerel model soğuk yükleme zaman aşımı ve MeMo adapter eksikliği nedeniyle tam LLM koşusu yapılmadı |

## 2. Gerçek Ölçülen Sayılar

- **`tests/` Birim ve Regresyon Paketi:** **94 / 94** geçti.
- **16 Sayfa Arayüz Kaydı (`test_pages_registry_has_16_pages`):** **1 / 1** geçti.
- **Altın SQL Veri Sızıntısı Analizi (`40` senaryo vs `60` few-shot):** **23 / 40** temiz şablon, **17 / 40** AST/soru çakışması (**8 / 40** tam/normalize soru eşleşmesi).
- **Canlı LLM (`E0`/`E1`/`E2`) Başarı Oranı:** **OLCULMEDI** (tahmin edilmemiştir).

## 3. Otomatik Canlı Ölçüm Tablosu (`scripts/run_eval.py`)

<!-- EVAL_RESULTS:START -->
**Son Değerlendirme Zamanı (UTC):** `2026-12-20T07:07:19Z`  
**Durum:** `OLCULMEDI` — PostgreSQL erişimi yok (DSN tanımlı değil: SQLDENE_ADMIN_DSN ortam değişkeni tanımlı değil. Lütfen .env.example dosyasındaki şablona göre ayarlayın veya açıkça dsn parametresi verin.)  
**Model:** `qwen3.5:4b` | **Tekrar:** `1` | **Şemalar (3):** `clinic_eval, hr_eval, lab` | **Toplam Vaka:** `45` | **Sızıntı Kapısı:** `GECTI (0 ihlal)`

| Mod | Durum | EX | EM | Latency p50 | Latency p95 | Repair Recovery | False-Clarify | Missed-Clarify |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `E0` | `OLCULMEDI` | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI |
| `E1` | `OLCULMEDI` | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI |
| `E1+graph` | `OLCULMEDI` | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI |
<!-- EVAL_RESULTS:END -->

## 4. Koşullu Kabul Gerekçesi ve Sonraki Adım

Mimari, güvenlik, veri yükleme, bağlam oluşturma, RAG ve arayüz oturum izolasyonu katmanlarının tamamı otomatik regresyon testleriyle doğrulanmıştır (**94/94**). Tam `KABUL` için `docs/denetim/GERCEK_KABUL_CALISTIRMA_REHBERI.md` adımları izlenerek canlı Ollama (`qwen3.5:4b`) ile 40 soruluk benchmark ve manuel 12. sayfa kabul turu çalıştırılmalıdır.
