# Sentetik Benchmark v1 — GitHub Actions

İki sabit seed (42 ve 2026), her seed için 50.250 kayıt, toplam 100.500 kayıt. CSV dosyaları CI sırasında üretilir ve GitHub Actions artifact olarak indirilir. 40 soru ve bağımsız Python referans hesaplaması repo içinde sürümlenir.

- Otomatik push CI: 80 PostgreSQL / Python oracle karşılaştırması + 6 negatif kontrol + pytest; ardından 12 gerçek CPU Qwen smoke deneyi (3 soru × 2 seed × 2 mod).
- Actions > Synthetic PostgreSQL benchmark > Run workflow: none, smoke veya full (40 × 2 × 2 = 160) gerçek CPU Qwen deneyi. GitHub dakikası tüketir. Model indirilir; ücretli LLM API veya API anahtarı yoktur. E0/E1 ayrı job. Başarısız SQL'ler JSON'da FAIL olarak kalır; job başarı durumu model doğruluğu anlamına gelmez.
- MeMo E2: eğitimli adapter gerektirir; GitHub-hosted CPU workflow'da etkin değildir. Eğitim ve bağımsız test yapılmadan E2 başarı oranı raporlanmaz.
- İleri SQL (CTE, window vb.) mevcut güvenlik politikasında desteklenmez; benchmark mevcut SELECT kapsamını ölçer.
- Veriler tamamen sentetiktir, yalnızca izole Docker PostgreSQL'ye yüklenir.
- Top-N için sıra karşılaştırılır, diğer sonuçlarda çoklu küme eşitliği kullanılır. SQL alias ismi değil, değerler değerlendirilir.
- Test soruları few-shot koleksiyonuna eklenmez. İş kuralı seti henüz 4 kuraldır.

Yerel komutlar: `docker compose up -d --wait`, `python -m benchmark.run --mode oracle`, `python -m benchmark.run --mode base --scope smoke`. Sonuçlar outputs/benchmark klasörüne yazılır.
