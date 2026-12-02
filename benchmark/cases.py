"""40 frozen questions, reference SQL and independent Python oracles."""
from collections import Counter, defaultdict
from decimal import Decimal
from datetime import date

def cases():
    out=[]
    def add(q,sql,tables,kind,args=(),rules=()):
        out.append(dict(id=f'Q{len(out)+1:03d}',question=q,sql=sql,tables=tables,kind=kind,args=args,rules=rules))
    for city in ['Trabzon','Ankara','İstanbul','Gaziantep']:
        add(f'{city} ilinde kaç müşteri kayıtlı?',f"SELECT COUNT(*) FROM lab.customers WHERE city='{city}'",['customers'],'city_count',(city,))
    for cat in ['Elektronik','Kırtasiye','Ev','Spor']:
        add(f'{cat} kategorisindeki ürün sayısı nedir?',f"SELECT COUNT(*) FROM lab.products WHERE category='{cat}'",['products'],'cat_count',(cat,))
    for month,name in [(1,'Ocak'),(6,'Haziran'),(11,'Kasım'),(12,'Aralık')]:
        lo=f'2026-{month:02d}-01'; hi=f'2026-{month+1:02d}-01' if month<12 else '2027-01-01'
        where=f"o.order_date >= '{lo}' AND o.order_date < '{hi}'"
        add(f'2026 {name} ayında kaç tamamlanmış sipariş var?',f"SELECT COUNT(*) FROM lab.orders o WHERE o.status='completed' AND {where}",['orders'],'month_count',(month,))
        add(f'2026 {name} ayının toplam cirosu kaç TL?',f"SELECT SUM(i.net_amount) FROM lab.order_items i JOIN lab.orders o ON o.id=i.order_id WHERE o.status='completed' AND {where}",['orders','order_items'],'month_revenue',(month,),['BR01','BR04'])
        add(f'2026 {name} ayında kaç adet ürün satıldı?',f"SELECT SUM(i.quantity) FROM lab.order_items i JOIN lab.orders o ON o.id=i.order_id WHERE o.status='completed' AND {where}",['orders','order_items'],'month_qty',(month,),['BR02','BR04'])
    for city in ['Trabzon','Ankara','İstanbul','İzmir']:
        add(f'{city} müşterilerinin toplam net satış tutarı nedir?',f"SELECT SUM(i.net_amount) FROM lab.customers c JOIN lab.orders o ON c.id=o.customer_id JOIN lab.order_items i ON o.id=i.order_id WHERE c.city='{city}' AND o.status='completed'",['customers','orders','order_items'],'city_revenue',(city,),['BR01','BR04'])
    for cat in ['Elektronik','Giyim','Spor','Ev']:
        add(f'{cat} ürünlerinden kazanılan toplam ciro nedir?',f"SELECT SUM(i.net_amount) FROM lab.products p JOIN lab.order_items i ON p.id=i.product_id JOIN lab.orders o ON i.order_id=o.id WHERE p.category='{cat}' AND o.status='completed'",['products','orders','order_items'],'cat_revenue',(cat,),['BR01','BR04'])
    add('Her şehir için tamamlanan sipariş sayısını göster.', "SELECT c.city,COUNT(o.id) FROM lab.customers c JOIN lab.orders o ON c.id=o.customer_id WHERE o.status='completed' GROUP BY c.city ORDER BY c.city",['customers','orders'],'city_group')
    add('Her ürün kategorisi için toplam ciroyu getir.', "SELECT p.category,SUM(i.net_amount) FROM lab.products p JOIN lab.order_items i ON p.id=i.product_id JOIN lab.orders o ON o.id=i.order_id WHERE o.status='completed' GROUP BY p.category ORDER BY p.category",['products','orders','order_items'],'cat_group',rules=['BR01','BR04'])
    add('Cirosu en yüksek 5 müşteri kim? Müşteri kimliği, adı ve ciroyu göster; eşitlikte küçük kimlik önce gelsin.',"SELECT c.id,c.name,SUM(i.net_amount) AS ciro FROM lab.customers c JOIN lab.orders o ON c.id=o.customer_id JOIN lab.order_items i ON o.id=i.order_id WHERE o.status='completed' GROUP BY c.id,c.name ORDER BY ciro DESC,c.id LIMIT 5",['customers','orders','order_items'],'top_customer',rules=['BR01','BR04'])
    add('Satış adedi en yüksek 3 ürün hangileri? Ürün kimliği, adı ve adedi göster; eşitlikte küçük kimlik önce.',"SELECT p.id,p.name,SUM(i.quantity) AS adet FROM lab.products p JOIN lab.order_items i ON p.id=i.product_id JOIN lab.orders o ON o.id=i.order_id WHERE o.status='completed' GROUP BY p.id,p.name ORDER BY adet DESC,p.id LIMIT 3",['products','orders','order_items'],'top_product',rules=['BR02','BR04'])
    add('Hiç sipariş vermemiş müşterilerin sayısı kaç?','SELECT COUNT(*) FROM lab.customers c LEFT JOIN lab.orders o ON c.id=o.customer_id WHERE o.id IS NULL',['customers','orders'],'unused_customers')
    add('Hiç sipariş kaleminde yer almamış ürün sayısı kaç?','SELECT COUNT(*) FROM lab.products p LEFT JOIN lab.order_items i ON p.id=i.product_id WHERE i.id IS NULL',['products','order_items'],'unused_products')
    add('2026-12-31 itibarıyla son 90 günde (3 Ekim–31 Aralık dahil) aktif müşteri sayısı nedir?', "SELECT COUNT(DISTINCT customer_id) FROM lab.orders WHERE status='completed' AND order_date >= '2026-10-03' AND order_date < '2027-01-01'",['orders'],'active',rules=['BR03'])
    add('2026 yılında iptal edilen sipariş sayısı kaç?', "SELECT COUNT(*) FROM lab.orders WHERE status='cancelled' AND order_date >= '2026-01-01' AND order_date < '2027-01-01'",['orders'],'cancelled')
    add('Tamamlanmış siparişlerdeki en yüksek tek kalem net tutarı nedir?', "SELECT MAX(i.net_amount) FROM lab.order_items i JOIN lab.orders o ON o.id=i.order_id WHERE o.status='completed'",['orders','order_items'],'max',rules=['BR04'])
    add('Tamamlanmış siparişlerdeki en düşük tek kalem net tutarı nedir?', "SELECT MIN(i.net_amount) FROM lab.order_items i JOIN lab.orders o ON o.id=i.order_id WHERE o.status='completed'",['orders','order_items'],'min',rules=['BR04'])
    add('2026 Kasım ayında sipariş vermiş benzersiz müşteri sayısı kaç? İptaller dahil.', "SELECT COUNT(DISTINCT customer_id) FROM lab.orders WHERE order_date >= '2026-11-01' AND order_date < '2026-12-01'",['orders'],'distinct')
    add('2027 yılında tamamlanmış sipariş sayısı kaç?', "SELECT COUNT(*) FROM lab.orders WHERE status='completed' AND order_date >= '2027-01-01' AND order_date < '2028-01-01'",['orders'],'empty')
    assert len(out)==40 and len({x['question'] for x in out})==40
    return out

def expected(case,rows):
    k=case['kind']; a=case['args'][0] if case['args'] else None
    cs={x[0]:x for x in rows['customers']}; ps={x[0]:x for x in rows['products']}
    os={x[0]:x for x in rows['orders']}
    completed=[o for o in os.values() if o[3]=='completed']
    sales=[(i,os[i[1]]) for i in rows['order_items'] if os[i[1]][3]=='completed']
    scalar=lambda x:[(x,)]
    if k=='city_count': return scalar(sum(c[2]==a for c in cs.values()))
    if k=='cat_count': return scalar(sum(p[2]==a for p in ps.values()))
    if k=='month_count': return scalar(sum(o[2].month==a for o in completed))
    if k in ('month_revenue','month_qty'):
        return scalar(sum(i[4 if k=='month_revenue' else 3] for i,o in sales if o[2].month==a))
    if k=='city_revenue': return scalar(sum(i[4] for i,o in sales if cs[o[1]][2]==a))
    if k=='cat_revenue': return scalar(sum(i[4] for i,o in sales if ps[i[2]][2]==a))
    if k=='city_group': return list(Counter(cs[o[1]][2] for o in completed).items())
    if k in ('cat_group','top_customer','top_product'):
        totals=defaultdict(Decimal)
        for i,o in sales:
            key=ps[i[2]][2] if k=='cat_group' else o[1] if k=='top_customer' else i[2]
            totals[key]+=i[3] if k=='top_product' else i[4]
        if k=='cat_group': return list(totals.items())
        names=cs if k=='top_customer' else ps
        return [(key,names[key][1],v) for key,v in sorted(totals.items(),key=lambda kv:(-kv[1],kv[0]))[:5 if k=='top_customer' else 3]]
    if k=='unused_customers': return scalar(len(set(cs)-{o[1] for o in os.values()}))
    if k=='unused_products': return scalar(len(set(ps)-{i[2] for i in rows['order_items']}))
    if k=='active': return scalar(len({o[1] for o in completed if date(2026,10,3)<=o[2]<=date(2026,12,31)}))
    if k=='cancelled': return scalar(sum(o[3]=='cancelled' for o in os.values()))
    if k in ('max','min'): return scalar((max if k=='max' else min)(i[4] for i,o in sales))
    if k=='distinct': return scalar(len({o[1] for o in os.values() if o[2].month==11}))
    if k=='empty': return scalar(0)
    raise ValueError(k)
