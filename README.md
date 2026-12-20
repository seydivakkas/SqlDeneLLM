# SqlDeneLLM v3 — TRSQL Studio

![License: All Rights Reserved](https://img.shields.io/badge/license-All%20Rights%20Reserved-red?style=flat-square)

Tamamen yerel çalışan, API anahtarı gerektirmeyen **Türkçe Text-to-SQL**, **4 bileşenli RAG + deneysel Bilgi Grafı (Graph RAG)**, **deterministik iş kuralları & Context Builder 2.0 (CB01–CB12)** ve **16 sayfalı Streamlit TRSQL Studio** platformu. (MeMo LoRA modülü deneyseldir ve varsayılan olarak kapalıdır: `ENABLE_EXPERIMENTAL_MEMO=false`.)

![TRSQL Studio 16 Sayfalık Canlı Demo](docs/tanitim/trsql_demo.gif)

## 🧒 ELI5 — 5 Yaşındaki Çocuğa Anlatır Gibi: Bu Proje Ne İşe Yarar?

Elinde dev bir **oyuncak kütüphanesi** (şirketin Excel/CSV tabloları ve veritabanı) olduğunu düşün. Normalde bu kütüphaneden *"Geçen ay en çok hangi 3 müşteri alışveriş yaptı?"* diye bir şey bulmak için **SQL** denen özel bir bilgisayar dili bilmen gerekir.

**TRSQL Studio** senin yerine bu işi yapan **akıllı ve çok dikkatli bir kütüphaneci** gibi çalışır:

1. **Dosyalarını getirirsin:** Excel veya CSV dosyalarını yüklersin; kütüphaneci tabloları temizler, hangi tablonun hangisine bağlı olduğunu (ER diyagramı) otomatik çizer.
2. **Türkçe sorarsın:** Günlük Türkçe ile sorunu yazarsın. Eğer sorun eksikse (mesela *"En iyi müşteriler kimler?"* dersen), kafasına göre tahmin yürütmez; *"Ciroya göre mi, sipariş sayısına göre mi?"* diye **sana geri sorar**.
3. **Doğru raflara bakar (RAG + Bilgi Grafı):** Tüm kütüphaneyi karıştırmak yerine sadece sorunla ilgili tabloları, şirket kurallarını ve örnekleri seçer.
4. **Sorguyu yazar ama senden izin alır:** SQL sorgusunu hazırlar, zararlı bir şey (silme/değiştirme) veya gizli bilgi (TCKN, şifre vb.) içermediğini kontrol eder, sonra **"Çalıştırayım mı?"** diye senin onayını ister.
5. **Grafik ve rapor çıkarır:** Onay verdiğinde cevabı tablo, renkli grafik ve PDF raporu olarak önüne koyar. Üstelik bunların **tamamı senin kendi bilgisayarında** yapılır; hiçbir veri internete gönderilmez.

## Sabit (FROZEN) Mimari Sözleşmesi

| Bileşen | Karar |
| --- | --- |
| LLM | `Qwen3.5-4B` (Yerel Ollama, `localhost:11434`, `temperature=0`, `num_ctx=4096`) |
| Veritabanı | `PostgreSQL 16` (`lab` şeması: 4 tablo, 15 sütun, 3 Foreign Key) |
| RAG-01 | Schema Linking (Türkçe kavram + ek çözümleme) |
| RAG-02 | Hybrid Retrieval (BM25 + yerel `multilingual-e5-small` / Trigram + RRF) |
| RAG-03 | Foreign Key Graph (BFS en kısa JOIN yolu) |
| RAG-04 | Few-Shot Retrieval (60 soru–SQL örneği) |
| Bilgi Grafı (Graph RAG) | Deneysel; saf Python çok-tipli PPR yayılımı (`sqldene/bilgi_grafi.py`, sıfır dış servis; doğruluk katkısı henüz ölçülmedi) |
| MeMo | Deneysel / varsayılan kapalı (`ENABLE_EXPERIMENTAL_MEMO=false`); diskte eğitilmiş adapter yok, üretim yolunda kullanılmaz |
| Çalışma Ortamı | Tamamen yerel (API anahtarı kullanılmaz) |

> **Ölçüm Durumu (Dürüstlük Notu):** RAG, Bilgi Grafı (Graph RAG) ve deneysel MeMo katmanlarının canlı yerel LLM (`Qwen3.5-4B`) üzerindeki doğruluk artışı bu denetimde **henüz ölçülmemiştir (`ÖLÇÜLMEDİ`)**. Üretim yolunda doğruluk garantisi iddia edilmez; deterministik iş kuralları ve onaylı KPI'lar şema profilinden (`data/profiles/*.json`) okunur.

## Klasör Yapısı

- `sqldene/` — Ana yapay zekâ ve SQL motoru (`durum_makinesi.py`, `sorgu_orkestratoru.py`, `hassas_veri.py`, `sizinti_analizi.py`, `bilgi_grafi.py`, `bilgi_tabani.py`, `rag_motoru.py`, `iliski_grafi.py`, `baglam.py`, `baglam_olusturucu/`, `veri_yukleme/`, `veri_setleri.py`, `calisma_zamani.py`, `sonuc_zekasi.py`, `yansima_uretimi.py`, `bellek.py`, `bellek_yonetimi.py`, `degerlendirme.py`)
- `data/` — Bilgi ve eğitim veri setleri (`catalog.json`, `schema_dictionary.json`, `turkish_synonyms.json`, `foreign_keys.json`, `few_shot.jsonl`, `eval.json`, `datasets.json`)
- `veritabani/` — PostgreSQL 16 başlangıç şeması (`baslangic.sql`)
- `kiyaslama/` — Sentetik veri üretici, 40 Gold SQL + Python Oracle, 100 Senaryo (`Q001–Q100`), 12 varyant, sızıntı ayrıştırmalı hata analizi ve raporlama
- `arayuz/` ve `uygulama.py` — 16 sayfalı TRSQL Studio Streamlit arayüzü
- `tests/` ve `ui_tests/` — Birim, regresyon ve arayüz kabul testleri
- `docs/` — Teknik dokümantasyon, PoC denetim raporları (`docs/denetim/NIHAI_POC_KABUL_RAPORU.md`) ve tanıtım paketi

## Arayüz Sayfalarım (16 Sayfalık TRSQL Studio)

Projenin tüm mimarisini ve arayüz işlevlerini içeren ekran görüntülü Word kılavuzunu ([TRSQL_Studio_Proje_Tanitim_ve_Arayuz_Kilavuzu.docx](docs/tanitim/TRSQL_Studio_Proje_Tanitim_ve_Arayuz_Kilavuzu.docx)) veya interaktif sunum sayfasını ([docs/tanitim/index.html](docs/tanitim/index.html)) inceleyebilirsiniz.

### Genel

#### 01 · Genel Bakış
Hızlı Türkçe soru → SQL önizleme, canlı RAG-01..04 telemetrisi, veri hazırlama ilerleme çubuğu ve sabit mimari özeti.

![01 · Genel Bakış](docs/tanitim/ekran_goruntuleri/01.png)

---

### Veri Hazırlama (L0–L1)

#### 02 · Veri Kaynakları
CSV, TSV, çok sekmeli Excel (`.xlsx`), JSON dosyaları veya yerel klasörlerden atomik modlarla (`yenile` / `yeni` / `ekle`) PostgreSQL şeması oluşturma.

![02 · Veri Kaynakları](docs/tanitim/ekran_goruntuleri/02.png)

#### 03 · Dosya Keşfi
Yüklenen dosyaların satır/sütun sayısı, kodlama, ayraç algılama ve örnek şirket veri seti keşfi.

![03 · Dosya Keşfi](docs/tanitim/ekran_goruntuleri/03.png)

#### 04 · Veri Önizleme
Ham tabloların sayfalama, boş değer oranı ve sütun istatistikleriyle önizlenmesi.

![04 · Veri Önizleme](docs/tanitim/ekran_goruntuleri/04.png)

#### 05 · Veri Temizleme
Boşluk kırpma (trim), yinelenen sütun adlarını (`_2`, `_3`) tekilleştirme ve güvenli PostgreSQL tanımlayıcılarına dönüştürme.

![05 · Veri Temizleme](docs/tanitim/ekran_goruntuleri/05.png)

#### 06 · Şema Eşleme
`ALLOWED_PG_TYPES` beyaz listesiyle PostgreSQL veri tipi seçimi ve tekil/bileşik Birincil Anahtar (PK) düzenleme.

![06 · Şema Eşleme](docs/tanitim/ekran_goruntuleri/06.png)

#### 07 · Tablo İlişkileri
Otomatik/manuel tekil ve bileşik FK tanımlama; ok üstü etiketli (`N:1`, `BİLEŞİK`) ve veri tipli dinamik ER diyagramı.

![07 · Tablo İlişkileri](docs/tanitim/ekran_goruntuleri/07.png)

---

### Veri Zekâsı (L1–L5)

#### 08 · PostgreSQL Veri Merkezi
Canlı şema/tablo tarayıcı, `check_schema_integrity` ile PK benzersizliği ve FK referans bütünlüğü doğrulama.

![08 · PostgreSQL Veri Merkezi](docs/tanitim/ekran_goruntuleri/08.png)

#### 09 · Knowledge Dataset Factory
Her yeni veri seti için otomatik alan profili, Türkçe eşanlamlılar, onaylı KPI'lar, iş kuralları ve sentetik few-shot üretimi.

![09 · Knowledge Dataset Factory](docs/tanitim/ekran_goruntuleri/09.png)

#### 10 · RAG Bilgi Merkezi
RAG-01 kavram eşleme düzenleyici, BM25 + E5 + RRF skorları ve **Bilgi Grafı (Graph RAG PPR)** alt-graf inceleyici.

![10 · RAG Bilgi Merkezi](docs/tanitim/ekran_goruntuleri/10.png)

#### 11 · İş Kuralları ve Context Builder 2.0
Deterministik iş kuralları, onaylı semantik KPI tanımları, Context Builder 2.0 (`CB01–CB12`) token bütçesi/çelişki adımları ve varsayılan kapalı deneysel MeMo bayrak durumu.

![11 · İş Kuralları ve Context Builder 2.0](docs/tanitim/ekran_goruntuleri/11.png)

---

### Sorgu ve Analiz (L6–L9)

#### 12 · Türkçe Sorgu Laboratuvarı
Dinamik netleştirme kartı, 3 turlu takip sorusu, `E0/E1` yan yana karşılaştırma (`E2` deneysel/varsayılan kapalı), SQLGlot + EXPLAIN doğrulaması ve insan onaylı yürütme.

![12 · Türkçe Sorgu Laboratuvarı](docs/tanitim/ekran_goruntuleri/12.png)

#### 13 · Sorgu Akışı (L0–L9)
Son sorgunun 24 durumlu Türkçe durum makinesi geçişlerini, sürelerini ve doğrulama kanıtlarını izleme ekranı.

![13 · Sorgu Akışı (L0–L9)](docs/tanitim/ekran_goruntuleri/13.png)

#### 14 · Analiz ve Raporlar
PostgreSQL `Decimal` destekli dinamik Plotly grafikleri, veriye dayalı Türkçe yorum, CSV/SQL ve PDF raporu indirme.

![14 · Analiz ve Raporlar](docs/tanitim/ekran_goruntuleri/14.png)

---

### Geliştirici (L8–L9)

#### 15 · Benchmark ve 100 Sorgu Test Lab
40 Altın SQL + Python Oracle, 100 senaryo (`Q001–Q100`), 12 dayanıklılık varyantı, sızıntı ayrımı ve ablasyon test alanı.

![15 · Benchmark ve 100 Sorgu Test Lab](docs/tanitim/ekran_goruntuleri/15.png)

#### 16 · Sistem Durumu
PostgreSQL 16, yerel Ollama modelleri, yerel E5 ve deneysel MeMo bayrak durumu sağlık kontrolleri.

![16 · Sistem Durumu](docs/tanitim/ekran_goruntuleri/16.png)

## Kurulum ve Çalıştırma

```bash
python -m pip install -r requirements.txt
docker compose up -d
streamlit run uygulama.py
```

*(İsteğe bağlı / deneysel)* MeMo LoRA eğitimi için ek bağımlılıklar (varsayılan kapalı, `ENABLE_EXPERIMENTAL_MEMO=true` gerektirir; doğruluk katkısı henüz ölçülmemiştir):

```bash
python -m pip install -r requirements-memo.txt
python -m sqldene.yansima_uretimi
```

## Bilimsel Değerlendirme ve Canlı Benchmark (`scripts/run_eval.py`)

Bu bölüm yalnızca `python scripts/run_eval.py --update-docs` çıktısından otomatik güncellenir; canlı Ollama + PostgreSQL koşusu yapılmayan değerler açıkça `OLCULMEDI` olarak kalır.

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

## Lisans

```text
ÖZEL LİSANS — TÜM HAKLAR SAKLIDIR

Telif Hakkı (c) 2026 Seydi Eryılmaz (@seydivakkas)

Bu yazılım ve ilgili tüm dosyalar ("Yazılım") yalnızca görüntüleme ve eğitim
amaçlı olarak paylaşılmıştır.

YASAKLAR:
  1. Kopyalanamaz, çoğaltılamaz, dağıtılamaz veya yeniden yayınlanamaz.
  2. Ticari veya ticari olmayan hiçbir projede kullanılamaz, değiştirilemez.
  3. Alt lisanslanamaz, satılamaz veya devredilemez.
  4. Tersine mühendislik yapılamaz.

İZİN VERİLEN KULLANIM:
  - GitHub üzerinde görüntüleme ve okuma.
  - Kişisel öğrenim amacıyla kodu inceleme (kopyalamadan).

YAZARIN AÇIK YAZILI İZNİ OLMAKSIZIN HİÇBİR KULLANIM HAKKI TANINMAZ.
İzin talepleri için: GitHub @seydivakkas
```
