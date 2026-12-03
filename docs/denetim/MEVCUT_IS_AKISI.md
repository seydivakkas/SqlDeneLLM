# MEVCUT İŞ AKIŞI ANALİZİ (FAZ 01 ÖNCESİ)

## Tespit Edilen Yapısal Sorunlar

1. **Dağınık Sorgu Yaşam Döngüsü**: `arayuz/sayfalar.py` (`12 · Türkçe Sorgu Laboratuvarı` ve `13 · Sorgu Akışı`), `kiyaslama/` ve `sqldene/calisma_zamani.py` farklı doğrulama ve durum işleme yolları kullanıyordu.
2. **İngilizce ve Dağınık Durum Kodları**: `REJECTED`, `NEEDS_CLARIFICATION`, `MODEL_UNAVAILABLE`, `SQL_READY`, `ANSWERED`, `NO_DATA` gibi durum kodları farklı modüllerde düz metin (`str`) olarak tanımlanıyordu; tip güvenliği ve geçiş denetimi yoktu.
3. **Demo ve Gerçek PostgreSQL Çıktısı Ayrımı**: Eski geçmiş ve durum kayıtlarında demo SQLite yürütmesi de `ANSWERED` altında kaydedilebiliyordu.
4. **Sorgu Kimliği (`sorgu_id`) ve İzlenebilirlik**: Sorgu hazırlama, onay, düzenleme, yürütme ve geçmiş kaydı aşamalarını tek bir `sorgu_id` ve bağlantı/şema parmak izi altında birleştiren merkezi bir orkestrasyon katmanı bulunmuyordu.
