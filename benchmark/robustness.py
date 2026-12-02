"""Held-out wording variants; same reference semantics and source IDs."""
PARAPHRASES={
 'Q001':"Trabzon'da ikamet bilgisi bulunan kayıtlı alıcıların toplam sayısı nedir?",
 'Q005':"Elektronik sınıfına ait katalog kalemlerinin adedini hesapla.",
 'Q009':"2026 yılının ilk ayında tamamlanan siparişlerin adedini ver.",
 'Q010':"Ocak 2026 net satış hasılatı TL cinsinden nedir?",
 'Q016':"Kasım 2026 döneminin tamamlanmış satışlardan elde edilen net geliri ne kadar?",
 'Q017':"Kasım 2026 boyunca tamamlanan satışların toplam ürün miktarını bul.",
 'Q021':"Trabzonlu alıcılara yapılan tamamlanmış satışların net bedel toplamı?",
 'Q025':"Elektronik sınıfındaki malların tamamlanan satışlarından doğan hasılatı hesapla.",
 'Q031':"Net satış geliri bakımından ilk beş alıcıyı kimlik, isim ve toplam tutarla listele; eşitlikte kimliği küçük olan önde.",
 'Q033':"Sipariş tablosunda hiç kaydı bulunmayan alıcıların adedi nedir?",
 'Q035':"31 Aralık 2026 sonu itibarıyla 3 Ekim dahil son 90 günlük dönemde tamamlanan siparişi olan farklı müşteri adedi?",
 'Q040':"2027 takvim yılı içinde tamamlanan işlemlerin sipariş adedi nedir?"
}

def variants(cases):
    return [dict(c,id=c['id']+'-TR',source_id=c['id'],question=PARAPHRASES[c['id']]) for c in cases if c['id'] in PARAPHRASES]
