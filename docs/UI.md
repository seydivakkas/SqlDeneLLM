# SqlDeneLLM — 12 sayfalı Streamlit laboratuvarı

Başlatma: `python -m pip install -r requirements.txt` ardından `python -m streamlit run app.py`.

| Ekran | Bağlı bileşen |
|---|---|
| Dashboard | katalog ve yüklenen sonuç kayıtları |
| Veri Setleri | gerçek sentetik CSV üretici, ZIP, canlı salt okunur COUNT |
| Şema Sözlüğü | statik katalog veya PostgreSQL introspection |
| Türkçe Sözlük | 200 kavram eşleştirmesi, sorgu genişletme ve arama |
| E5 Arama Laboratuvarı | BM25 + E5 + RRF skorları, embedding cache yönetimi, açıkça işaretlenen trigram önizleme |
| Foreign Key Graph | gerçek FK ve BFS graf genişletme |
| Few-Shot Dataset | 60 aday örnek, kategori filtresi ve PostgreSQL yürütme |
| MeMo Laboratory | 30 kural, QA split, adapter manifesti, yerel eğitim/değerlendirme ve QA artifact inceleme |
| Text-to-SQL | mevcut demo/base/rag/memo sorgu motoru |
| Benchmark Runner | GitHub workflow bağlantısı, mevcut DB üzerinde tek gerçek soru karşılaştırması |
| Error Analysis | yüklenmiş JSON kayıtlarından kategori ve SQL detayları |
| Comparison Dashboard | aynı run JSON yükleme, gerçek EX grafikleri |

Tam benchmark GitHub Actions üzerinden manuel çalıştırılır; MeMo eğitim/değerlendirme yerel arayüzde açık kullanıcı onayıyla da çalıştırılabilir. GitHub Actions artifact ZIP içindeki benchmark JSON dosyaları Comparison Dashboard'a yüklenebilir. Dosya sayımları kontrol edilir, fakat aynı run kaynağı kullanıcı tarafından doğrulanmalıdır. Rapor yoksa metrik gösterilmez. UI varsayılan olarak canlı DB veya model başlatmaz. Veri yükleme / TRUNCATE yalnızca mevcut benchmark CLI ve izole Docker DB üzerinde; UI CSV üretir ve DB sayımlarını okur.

UI acceptance workflow manuel tetiklendiğinde model indirmeden 12 sayfayı Streamlit AppTest ile dener. Gerçek DB, E5, Qwen ve MeMo işlemleri ayrı mevcut benchmark kabulüne bağlıdır. GitHub private repo için sürekli çalışan Streamlit host oluşturulmamıştır.

V3 değişiklikleri için [geliştirme durumu](DEVELOPMENT_V3.md). Yeni UI testleri çalıştırılmadı. MeMo eğitim işlemi yerel işlem sonlanana kadar arayüzü bekletir; ayrı barındırma yoktur.
