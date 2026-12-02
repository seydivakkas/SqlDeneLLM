# TRSQL aktarım hazırlığı

Temel prensip: PostgreSQL verileri bilir, RAG veritabanını tanır, MeMo iş kurallarını öğrenir, Qwen SQL üretir.

## Aktarım sınırı
Ana SorguMuhendisim_TRSQL reposuna bu geliştirme sırasında yazılmaz. SqlDeneLLM laboratuvarına ait sentetik schema lab, Docker kullanıcıları, benchmark soruları ve Streamlit deney ekranları ana uygulamanın gerçek veri alanına taşınmaz.

| Laboratuvar modülü | Ana proje için aktarım sözleşmesi |
|---|---|
| knowledge.py | Schema dictionary + kurum sözlüğü, tablo/sütun isimleri dinamik |
| rag.py | E5 yerel, BM25, RRF, cache, schema linking |
| fk_graph.py | Canlı PK/FK metadata üzerinden join planı |
| context.py | Şema + FK + örnek + kural bağlamı; Gold SQL yasak |
| runtime.py | Qwen3.5-2B üretim istemi ve sınırlı doğrulama onarımı |
| memory.py / management.py | Ayrı LoRA adapter ve eğitim manifesti; onaylı iş kuralları |
| ui/evidence.py | Benchmark JSON okuma ve kaynak ayrımı |

Aktarım öncesinde gerçek şema sözleşmeleri, SQL güvenlik politikası, mevcut uygulamanın API/DTO sınırları ve adapter uyumu incelenmelidir. Ana proje bağımsız geliştirme dalında entegre edilir. Şu aşamada testler kullanıcı talebiyle ertelendi; bu paket aktarım onayı veya performans garantisi değildir.
