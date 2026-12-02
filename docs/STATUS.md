# v0.1.0 — İlk deney paketi

| Kontrol | Durum |
|---|---|
| Python çekirdek testleri | 7 PASS |
| SQLGlot doğrulama test modülü | SKIP (bağımlılık bu ortamda yok) |
| Python compileall | PASS |
| Reflection QA JSONL üretimi | PASS (4 elle tanımlanan kural) |
| Docker/PostgreSQL gerçek bağlantısı | NOT RUN |
| Gerçek Qwen3.5-2B inference | NOT RUN |
| Gerçek E5 embedding | NOT RUN |
| MeMo LoRA eğitim/çıkarım | NOT RUN |
| Streamlit tarayıcı kabulü | NOT RUN |
| Execution Accuracy | NOT MEASURED |
| RTX 4070 VRAM | NOT MEASURED |

Sınırlar: 4 tablo, 3 few-shot örneği, 4 bellek eğitim çifti, 3 bağımsız SQL sorusu. Sentetik şema sözlüğü elle hazırlanmıştır; canlı katalog, sütun ve FK ilişkilerini PostgreSQL'den okur. E1 ve E2 örnek SQL'leri iş kuralı bilgisi içerebilir; bu yüzden E2 sonucunu tek başına parametrik bellek başarısı olarak yorumlamayın. MeMo için ayrı QA değerlendirmesi ve daha kapsamlı ablation gerekir. Bu sürüm üretim güvenlik onayı değildir; yalnızca sentetik laboratuvar verisinde kullanın.

GitHub: seydivakkas/SqlDeneLLM deposu erişilebilir hale geldi. İlk kaynak kod aktarımı için hazırlanmıştır. Ana TRSQL deposuna erişilmedi ve değiştirilmedi.
