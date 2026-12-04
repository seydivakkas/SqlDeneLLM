# TRSQL Entegrasyon Notları (`TRSQL_INTEGRATION.md`)

- Çekirdek motor (`sqldene/`) arayüzden (`arayuz/`, `uygulama.py`) tamamen bağımsızdır.
- `sqldene/baglam.py` köprüsü sayesinde `sqldene/baglam_olusturucu/` (`CB01–CB12`) mevcut çağrıları kırmadan ana TRSQL hattına entegre edilir.
- `sqldene/sorgu_orkestratoru.py` ve `sqldene/calisma_zamani.py` içindeki `inspect_question`, `validate`, `explain_cost_check` ve `execute` fonksiyonları tek giriş noktası üzerinden güvenlik, Türkçe durum makinesi (`sqldene/durum_makinesi.py`) ve salt-okunurluk garantisi sağlar.
