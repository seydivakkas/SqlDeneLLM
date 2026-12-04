# SqlDeneLLM v3 — TRSQL Studio

![License: All Rights Reserved](https://img.shields.io/badge/license-All%20Rights%20Reserved-red?style=flat-square)

Tamamen yerel çalışan, API anahtarı gerektirmeyen **Türkçe Text-to-SQL**, **4 bileşenli RAG**, **Context Builder 2.0 (CB01–CB12)**, **MeMo (LoRA Kurumsal Bellek)** ve **16 sayfalı Streamlit TRSQL Studio** platformu.

## Sabit (FROZEN) Mimari Sözleşmesi

| Bileşen | Karar |
| --- | --- |
| LLM | `Qwen3.5-4B` (Yerel Ollama, `localhost:11434`, `temperature=0`, `num_ctx=4096`) |
| Veritabanı | `PostgreSQL 16` (`lab` şeması: 4 tablo, 15 sütun, 3 Foreign Key) |
| RAG-01 | Schema Linking (Türkçe kavram + ek çözümleme) |
| RAG-02 | Hybrid Retrieval (BM25 + yerel `multilingual-e5-small` / Trigram + RRF) |
| RAG-03 | Foreign Key Graph (BFS en kısa JOIN yolu) |
| RAG-04 | Few-Shot Retrieval (60 soru–SQL örneği) |
| MeMo | Deneysel; `E2` modunda MeMo esinli LoRA kurumsal bellek (adapter yoksa `E1` yoluna düşer) |
| Çalışma Ortamı | Tamamen yerel (API anahtarı kullanılmaz) |

## Klasör Yapısı

- `sqldene/` — Ana yapay zekâ ve SQL motoru (`durum_makinesi.py`, `sorgu_orkestratoru.py`, `hassas_veri.py`, `sizinti_analizi.py`, `bilgi_tabani.py`, `rag_motoru.py`, `iliski_grafi.py`, `baglam.py`, `baglam_olusturucu/`, `veri_yukleme/`, `veri_setleri.py`, `calisma_zamani.py`, `sonuc_zekasi.py`, `yansima_uretimi.py`, `bellek.py`, `bellek_yonetimi.py`, `degerlendirme.py`)
- `data/` — Bilgi ve eğitim veri setleri (`catalog.json`, `schema_dictionary.json`, `turkish_synonyms.json`, `foreign_keys.json`, `few_shot.jsonl`, `eval.json`, `datasets.json`)
- `veritabani/` — PostgreSQL 16 başlangıç şeması (`baslangic.sql`)
- `kiyaslama/` — Sentetik veri üretici, 40 Gold SQL + Python Oracle, 100 Senaryo (`Q001–Q100`), 12 varyant, sızıntı ayrıştırmalı hata analizi ve raporlama
- `arayuz/` ve `uygulama.py` — 16 sayfalı TRSQL Studio Streamlit arayüzü
- `tests/` ve `ui_tests/` — Birim, regresyon ve arayüz kabul testleri
- `docs/` — Teknik dokümantasyon ve PoC denetim raporları (`docs/denetim/NIHAI_POC_KABUL_RAPORU.md`)

## Kurulum ve Çalıştırma

```bash
python -m pip install -r requirements.txt
docker compose up -d
streamlit run uygulama.py
```

MeMo LoRA eğitimi için ek bağımlılıklar:

```bash
python -m pip install -r requirements-memo.txt
python -m sqldene.yansima_uretimi
```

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
