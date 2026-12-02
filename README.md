# SqlDeneLLM

Ana **SorguMuhendisim_TRSQL** deposundan bağımsız, Türkçe Text-to-SQL mimari deney laboratuvarı. Üretim sistemi değildir.

> PostgreSQL verileri bilir, RAG veritabanını tanır, MeMo iş kurallarını öğrenir, Qwen SQL üretir.

```mermaid
flowchart TD
    Q[Türkçe soru] --> R[Schema Linking + Hybrid Retrieval]
    R --> G[Foreign Key Graph]
    G --> F[Few-Shot Retrieval]
    F --> C[Bağlam oluşturucu]
    Q --> M[MeMo: ayrı LoRA bellek]
    M -. E2 .-> C
    C --> L[Qwen3.5-2B / Ollama]
    L --> V[SQLGlot / SELECT kontrolü]
    V --> P[(PostgreSQL / read-only)]
    P --> O[Tablo / grafik / CSV]
```

## Deneyler

| Mod | Ne çalışır? |
|---|---|
| demo | Sabit sentetik katalog + BM25 ve karakter trigramı + RRF, FK grafı ve örnek seçimi. Gerçek embedding/LLM/DB yok. |
| base (E0) | Canlı şema + Qwen3.5-2B + gerçek PostgreSQL |
| rag (E1) | Dört sabit RAG bileşeni; ilgili iş kuralları bağlamda |
| memo (E2) | E1'in şema/örnek mekanizmaları; getirilen iş kuralları yerine bağımsız eğitilmiş MeMo yanıtı |

MeMo, makaledeki Memory as a Model fikrinin küçük deneysel uyarlamasıdır; tam Reflection QA sentezi veya makale sonuçlarının reprodüksiyonu değildir. 4 elle yazılmış eğitim çifti yalnızca smoke test başlangıcıdır. SQL modelinin ağırlıkları değiştirilmez. Bellek için aynı Qwen3.5-2B ailesinin ayrı HF kopyası ve LoRA adapter kullanılır. Eğitim yapılmadan E2 çalışmaz; hazır yanıtlarla taklit edilmez.

## 1. Kurulum (Windows PowerShell)

Python 3.11, Docker Desktop, Ollama ve Git kurulu olmalıdır. İlk kurulum ve model indirmeleri internet gerektirir; sonrasında yerel çalışma hedeflenir. API anahtarı gerekmez. Komutları repo kökünde çalıştırın.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
python -m streamlit run app.py
```

Bu adımla sentetik RAG önizlemesi açılır. Linux'ta sanal ortam aktivasyonu `source .venv/bin/activate`.

## 2. Gerçek Qwen ve PostgreSQL

```powershell
docker compose up -d
ollama pull qwen3.5:2b
```

Ollama'nın yerel servisi çalışıyor olmalıdır (`ollama serve` gerekirse ayrı terminalde). PostgreSQL yalnızca `127.0.0.1:55432` üzerinde yayınlanır. Örnek kullanıcı/parolalar sadece izole laboratuvar içindir. Dış sisteme veya kurumsal veriye bağlamayın. `SQLDENE_DSN` ile yalnızca ayrı, salt okunur lab bağlantısı değiştirilebilir. İlk başlatmada 4 tablo ve 15 satırdan oluşan sentetik veri yüklenir. Docker volume mevcutsa init.sql yeniden çalışmaz.

E1 için açık ağırlıklı çok dilli E5 modelini bir kez indirin:

```powershell
python -c "from huggingface_hub import snapshot_download; snapshot_download('intfloat/multilingual-e5-small', local_dir='models/multilingual-e5-small')"
```

Arayüzde E0 veya E1 seçin. E5 CPU üzerinde çalışır ve yerel dosyalarla yüklenir. Qwen'in SQL çıktısı SQLGlot ile ayrıştırılır, yalnızca izinli SELECT ve lab tabloları çalıştırılır. PostgreSQL salt okunur rolü, işlem modu, 5 saniye ve 1000 satır sınırları da kullanılır. Bu korumalar üretim güvenliği sertifikası değildir.

## 3. MeMo deneyi (isteğe bağlı, doğrulanmamış)

İlk önce E1'i çalıştırın. CUDA uyumlu PyTorch kurulumu gerekir (resmî PyTorch kurulum seçicisini kullanın); eğitim sırasında Ollama modelini bellekten çıkarın. RTX 4070 8 GB hedefi henüz ölçülmemiştir; OOM alınırsa başarısız olarak kaydedin. Eğitim ayrı bir checkpoint üzerinde yapılır.

```powershell
ollama stop qwen3.5:2b
python -m pip install -r requirements-memo.txt
python -c "from huggingface_hub import snapshot_download; snapshot_download('Qwen/Qwen3.5-2B', local_dir='models/qwen3.5-2b-hf')"
python -m sqldene.reflection
python -m sqldene.memory --epochs 8
```

Eğitim yalnızca QA yanıt tokenlarına loss uygular. LoRA `models/memo-adapter` altında saklanır. E2, bellek modeline kaynak kural metnini vermeden soru sorar; ayrı bellek CPU üzerinde çıkarım yapar (yavaş olabilir), sonuç SQL modeline bağlam olarak aktarılır. Dört QA ile genel öğrenme iddiası yapılamaz. Genişletilmiş ve bağımsız tutulan QA seti ile doğruluk ölçülmelidir. E2'de yanlış MeMo yanıtı SQL'in iş mantığını bozabilir; salt okunur doğrulama iş kuralı doğruluğu sağlamaz.

## 4. Ölçüm

```powershell
python -m sqldene.evaluate --mode base
python -m sqldene.evaluate --mode rag
python -m sqldene.evaluate --mode memo
```

`outputs/*.json`: SQL, bağlam, hata, gecikme ve gerçek sonuç eşitliği. Üç senaryo ilk kabul içindir; sıralama duyarsız sonuç karşılaştırması yapılır. Bunlar istatistiksel sonuç çıkarmaya yetmez. Few-shot soruları ayrı dosyadadır; aynı kurumsal kuralların bilinmesi beklenir. Oracle SQL'ler de PostgreSQL üzerinde yürütülür. Başarı ve donanım performansı uydurulmaz.

## Kaynaklar

- [MeMo: Memory as a Model](https://arxiv.org/abs/2605.15156) / [upstream](https://github.com/arunv3rma/MeMo)
- [Ollama Qwen3.5-2B](https://ollama.com/library/qwen3.5:2b)
- [Qwen3.5 Transformers](https://huggingface.co/docs/transformers/en/model_doc/qwen3_5)
- [Multilingual E5 Small](https://huggingface.co/intfloat/multilingual-e5-small)

## Durum

Yerel Python çekirdek testleri çalıştırıldı. Gerçek PostgreSQL, Qwen, E5 ve MeMo eğitimi bu teslim ortamında çalıştırılmadı. `docs/STATUS.md` ayrıntılı kabul durumunu içerir. Bu deney deposu ana TRSQL koduna bağımlı değildir.

## 12 sayfalı laboratuvar arayüzü

`python -m streamlit run app.py` ile Dashboard, Veri Setleri, Şema Sözlüğü, Türkçe Sözlük, E5, FK Graph, Few-Shot, MeMo, Text-to-SQL, Benchmark Runner, Error Analysis ve Comparison Dashboard ekranlarına erişilir. [Arayüz rehberi](docs/UI.md). Model ve DB gerektirmeyen sayfa kabul testleri ayrı GitHub Actions workflow'unda çalışır. Arayüz private GitHub reposunda kaynak kod olarak bulunur; canlı host değildir.

## Özellik geliştirme v3 (manuel test dönemi)

Schema Dictionary (15 sütun), Türkçe sözlük (200 eşleştirme), E5 bellek içi cache, FK planı, 60 aday few-shot, Context Builder, Qwen doğrulama onarımı ve MeMo yönetimi eklendi. [Geliştirme durumu](docs/DEVELOPMENT_V3.md) · [TRSQL aktarım rehberi](docs/TRSQL_INTEGRATION.md). Testler otomatik tetiklenmez; GitHub Actions > Run workflow ile veya yerel komutlarla kullanıcı başlatır. Yeni özelliklerin gerçek kabulü henüz yapılmadı.
