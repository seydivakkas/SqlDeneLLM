# Gerçek Kabul Çalıştırma Rehberi

Bu rehber, PoC sisteminin canlı PostgreSQL 16 ve yerel Ollama (`qwen3.5:4b`) üzerinde uçtan uca kabul testini yürütmek içindir.

## 1. Altyapıyı Başlatma

```powershell
docker compose up -d
ollama list
ollama pull qwen3.5:4b
```

## 2. Streamlit Arayüzünü Başlatma (Windows Python 3.14)

```powershell
python -m streamlit run uygulama.py --server.port 8501 --server.headless true --server.fileWatcherType none
```

Tarayıcıda `http://localhost:8501` adresini açın.

## 3. Uçtan Uca Manuel Kabul Akışı

1. **02 · Veri Kaynakları → 06 · Şema Eşleme → 07 · Tablo İlişkileri:** Çok tablolu bir CSV/Excel klasörü yükleyin, PK/FK ilişkilerini onaylayın (`SAVEPOINT` hatası veya `failed_fks` olmadığını doğrulayın).
2. **09 · Knowledge Dataset Factory:** Profil + eşanlamlılar + kuralları üretin ve kaydedin.
3. **12 · Türkçe Sorgu Laboratuvarı:** Aktif şema ve `qwen3.5:4b` seçiliyken Türkçe bir soru sorun, üretilen SQL'i onaylayıp PostgreSQL üzerinde çalıştırın, grafik ve PDF çıktısını indirin.

## 4. Bilimsel Benchmark Koşusu (Canlı LLM)

```powershell
python -m kiyaslama.calistir --scale 0.05
```

Çıktılar `outputs/benchmark/summary.json`, `summary.md` ve `accuracy.svg` içinde genel başarının yanında **Temiz (%)** ve `E2` için `memo_fallback` durumunu raporlar.
