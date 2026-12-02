# Full Benchmark v2 — GitHub üzerinden gerçek deneyler

- Oracle gate: 40 sabit soru × 2 veri dağılımı = 80 PostgreSQL / bağımsız Python oracle karşılaştırması; 6 yanlış sorgu kontrolü.
- E0 ve E1 full: 40 × 2 × 2 = 160 gerçek Qwen SQL üretimi. Gerçek Ollama Qwen3.5-2B, E1 için E5 + BM25 + RRF, FK grafı ve few-shot.
- 12 Türkçe anlamı korunmuş varyant × 2 seed × 2 mod = 48 ek sorgu. E2 tamamlanırsa 80 temel + 24 varyant eklenir.
- MeMo: 30 şemaya uygun kural, 300 şablon tabanlı eğitim QA, 60 dev QA, 100 test QA (90 bilinen kuralın yeni ifadesi + 10 bilinmeyen konu). Üç küme metinsel olarak ayrıdır; yeni kural genellemesi veya insan doğrulamalı geniş veri seti değildir. 60 dev QA ayrılmıştır, eğitim parametre seçimi henüz yapılmamıştır.
- MeMo CPU: ayrı Qwen3.5-2B BF16 LoRA modeli, 1 epoch. CPU OOM, zaman ve GitHub kotası engeli olabilir. Başarı uydurulmaz. Eğitim job 180 dk, eğitim adımı 135 dk, QA 35 dk ile sınırlıdır. GPU ölçümü yapılmaz.
- MeMo QA, modelin gerçekten ürettiği yanıtı sıkı normalize exact-match ile ölçer; anlamsal olarak doğru farklı ifade de FAIL olabilir. Tahminler ve adapter SHA-256 saklanır. E2 için 52 gerçek bellek yanıtı ayrı süreçte üretilir; SQL modeline yalnızca bu yanıt ile RAG şema/örnek bilgisi gider, kaynak iş kuralları gönderilmez. Few-shot örnekleri iş kurallarını içerebildiğinden E2 farkı tek başına saf bellek katkısı değildir.
- JSON hata kategorileri: oracle, retrieval, model, syntax, validator, permission, unknown table/column, timeout, execution ve result mismatch. Yanlış sonucun gerçek nedenini otomatik kategoriden çıkarsamayın.
- Report job: actual JSON -> summary.md, summary.json ve accuracy.svg. Eksik deney = NOT RUN / BLOCKED. E0/E1/E2 tamamlanmadan üçlü sonuç iddiası yok.
- Workflow yalnızca manuel Actions > Run workflow ile başlatılır; full/none/smoke ve memo_cpu seçenekleri korunur. GitHub dakika kotasını tüketebilir. Ücretli LLM API yok.
- Oracle hatasında model aşaması çalışmaz. Gold SQL hiçbir zaman LLM prompt'una verilmez. Model sonuçları başarısız olsa bile ölçüm olarak raporlanır.
- Ana SorguMuhendisim_TRSQL deposu değiştirilmez.

İlk run 46898891028: 32/80 referans PASS, 48 ORACLE_ERROR, model SKIPPED. AND/OR AST sınıflandırması düzeltmesi ile 40 Gold SQL regresyonu eklendi. Yeni CI sonucu doğrulanmadan giderildi sayılmaz.

## v3 notu

RAG veri sözlüğü, cache, prompt ve few-shot koleksiyonu değişmiştir. Önceki benchmark ölçümleri eski commit'e aittir; v3 sonuçları değildir. UI isteğe bağlı tek onarım kullanırken benchmark tek üretim ile çalışır. Yeni ölçümler kullanıcı tarafından başlatılacaktır.
