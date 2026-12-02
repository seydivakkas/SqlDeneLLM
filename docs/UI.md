# SqlDeneLLM — 12 sayfalı Streamlit laboratuvarı

Başlatma: `python -m pip install -r requirements.txt` ardından `python -m streamlit run app.py`.

| Ekran | Bağlı bileşen |
|---|---|
| Dashboard | katalog ve yüklenen sonuç kayıtları |
| Veri Setleri | gerçek sentetik CSV üretici, ZIP, canlı salt okunur COUNT |
| Şema Sözlüğü | statik katalog veya PostgreSQL introspection |
| Türkçe Sözlük | mevcut katalog sözcükleri; ayrı synonym expansion henüz yok |
| E5 Arama Laboratuvarı | mevcut BM25 + E5 + RRF; açıkça işaretlenen trigram önizleme |
| Foreign Key Graph | gerçek FK ve BFS graf genişletme |
| Few-Shot Dataset | mevcut örnekler, PostgreSQL yürütme |
| MeMo Laboratory | 30 kural, QA split üretimi, gerçek QA artifact inceleme |
| Text-to-SQL | mevcut demo/base/rag/memo sorgu motoru |
| Benchmark Runner | GitHub workflow bağlantısı, mevcut DB üzerinde tek gerçek soru karşılaştırması |
| Error Analysis | yüklenmiş JSON kayıtlarından kategori ve SQL detayları |
| Comparison Dashboard | aynı run JSON yükleme, gerçek EX grafikleri |

Tam benchmark ve MeMo eğitimi GitHub Actions üzerinden devam eder; arayüz bunları tarayıcıdan otomatik tetiklemez. GitHub Actions artifact ZIP içindeki benchmark JSON dosyaları Comparison Dashboard'a yüklenebilir. Dosya sayımları kontrol edilir, fakat aynı run kaynağı kullanıcı tarafından doğrulanmalıdır. Rapor yoksa metrik gösterilmez. UI varsayılan olarak canlı DB veya model başlatmaz. Veri yükleme / TRUNCATE yalnızca mevcut benchmark CLI ve izole Docker DB üzerinde; UI CSV üretir ve DB sayımlarını okur.

Yeni UI acceptance workflow model indirmeden 12 sayfayı Streamlit AppTest ile dener. Gerçek DB, E5, Qwen ve MeMo işlemleri ayrı mevcut benchmark kabulüne bağlıdır. GitHub private repo için sürekli çalışan Streamlit host oluşturulmamıştır.
