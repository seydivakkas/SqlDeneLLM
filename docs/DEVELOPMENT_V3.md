# SqlDeneLLM — Özellik geliştirme v3

Kullanıcının kararı: önce özellikler, gerçek testler daha sonra. Otomatik push/PR test tetiklemeleri manuel workflow_dispatch olarak ayarlandı; mevcut test dosyaları korunur, geçmiş ve halen yürüyen run'lar değiştirilmez.

| Sıra | Durum |
|---|---|
| Schema Dictionary | 4 tablo, 15 sütun, tür/anahtar/birim metadata |
| Türkçe sözlük | 200 kurallı eşleştirme, 20 kavram grubu, longest phrase match, orijinal soru korunur |
| E5 | Gerçek yerel E5, bounded process cache; yeniden başlatmada cache silinir |
| BM25/E5/RRF | Sözlükle lexical expansion, E5 original query, skor ve sıralama çıktısı |
| Foreign Key Graph | BFS alternatif en kısa yollar, bağlantı planı, belirsizlik/disconnection kaydı |
| Few-shot | 60 aday örnek, 6 kategori, verified=false; canlı kabul bekliyor |
| Context Builder | Şema ve ilişkiler, sınırlı açıklama, aday örnek ve iş kuralları |
| Qwen | PostgreSQL odaklı prompt, UI'da isteğe bağlı tek doğrulama onarımı; benchmark tek üretim |
| MeMo | 30 kural, 300/60/100 QA, eğitim manifesti, adapter-rapor hash eşleştirme, yerel yönetim |
| UI | 12 ekran, yeni veri/sorgu/cache/MeMo bağlantıları |
| Dashboard | İçe aktarılan gerçek JSON, EX, gecikme, schema recall, hata kategorileri |
| TRSQL | Aktarım rehberi; ana repo değişmez |

60 örneğin yürütme/doğruluk onayı yoktur; RAG aday örneklerini biçim rehberi olarak alır. 200 eşleştirme yalnızca eş anlamlı kelimeler değil; alan, metrik, durum değeri ve iş kuralı takma adlarını da içerir. Çok dilli E5 ağırlıkları repoya konulmaz. MeMo işlemleri UI'da açık kullanıcı onayıyla yerel subprocess olarak çalıştırılır ve işlem bitene kadar ekran bekler. Canlı GitHub API artifact çekme veya sürekli web barındırma yoktur. Raporlar yerel dosyadan veya kullanıcının seçtiği aynı run JSON'larından okunur.

Yeni model/DB/SQL/GUI testleri bu aşamada çalıştırılmamıştır. Kod, veri ve arayüz entegrasyonu kabul bekler.
