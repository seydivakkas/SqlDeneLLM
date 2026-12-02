# TRSQL Entegrasyon Notları (`TRSQL_INTEGRATION.md`)

- Çekirdek motor (`sqldene/`) arayüzden (`ui/`, `app.py`) tamamen bağımsızdır.
- `sqldene/context.py` köprüsü sayesinde `context_builder` (`CB01–CB12`) mevcut çağrıları kırmadan ana TRSQL hattına entegre edilebilir.
- `sqldene/runtime.py` içindeki `inspect_question`, `validate` ve `execute` fonksiyonları tek giriş noktası üzerinden güvenlik ve salt-okunurluk garantisi sağlar.
