# İŞ KURALLARI DENETİMİ RAPORU (FAZ 09 — G4)

## Yapılan Güçlendirmeler

1. **Onaylı Kural Kapsamı (`sqldene/kural_denetcisi.py`)**: `_rule_is_active` ile taslak (`approved=False`, `status="TASLAK"`) veya kullanım dışı kuralların denetime/prompta girmesi engellendi.
2. **Kural Sınıflandırması**: Tüm uyarılar `ZORUNLU_KURAL` ve `TAVSIYE_KURALI` olarak ayrıştırıldı.
3. **SQLGlot AST Denetimi (F09.03)**:
   - `MISSING_COMPLETED_FILTER` kontrolü ham metin yerine AST `WHERE` düğümleri üzerinde yapılıyor (SQL yorumu `-- completed` ile atlatılamaz).
   - `NON_DISTINCT_CUSTOMER_COUNT` kontrolü `exp.Count` / `exp.Distinct` AST düğümlerinde doğrulanıyor.
   - `MISSING_LIMIT` ve `ORDER_DIRECTION_MISMATCH` (`exp.Ordered` `DESC`/`ASC`) AST üzerinden denetleniyor.
4. **SQL Onarım Sınırları (F10.03 — `calisma_zamani.py`)**: `repair_sql` güvenlik ihlallerini veya bağlantı hatalarını onarmaya çalışmadan durdurur ve en fazla `2` onarım denemesi yapar.
