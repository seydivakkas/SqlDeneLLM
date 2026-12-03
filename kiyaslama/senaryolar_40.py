"""40 referans soru, Gold SQL ve SQL kullanmadan doğrulama yapan Python Oracle motoru."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from kiyaslama.veri_ureticisi import BASE_PRODUCTS, CITIES


def _build_cases() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def add(cid: str, question: str, category: str, sql: str, ordered: bool, kind: str, spec: dict[str, Any]) -> None:
        out.append({
            "id": cid,
            "question": question,
            "category": category,
            "gold_sql": sql,
            "ordered": ordered,
            "kind": kind,
            "spec": spec,
        })

    # C01–C04: Genel KPI toplamları
    add("C01", "Tamamlanan tüm siparişlerin toplam cirosu kaç TL?", "KPI",
        "SELECT ROUND(SUM(oi.net_amount), 2) AS ciro FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id WHERE o.status = 'completed';",
        False, "total_revenue", {})
    add("C02", "2026-11 döneminde tamamlanan siparişlerin toplam cirosu kaç TL?", "KPI / Dönem",
        "SELECT ROUND(SUM(oi.net_amount), 2) AS ciro FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id WHERE o.status = 'completed' AND o.order_date >= DATE '2026-11-01' AND o.order_date < DATE '2026-12-01';",
        False, "month_revenue", {"month": "2026-11"})
    add("C03", "Tamamlanan sipariş sayısı toplamda kaçtır?", "KPI / Sayım",
        "SELECT COUNT(*) AS siparis_sayisi FROM lab.orders o WHERE o.status = 'completed';",
        False, "completed_order_count", {})
    add("C04", "Tamamlanan siparişlerde toplam brüt kâr kaç TL?", "KPI / Kâr",
        "SELECT ROUND(SUM(oi.net_amount - oi.quantity * p.unit_cost), 2) AS brut_kar FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.products p ON p.product_id = oi.product_id WHERE o.status = 'completed';",
        False, "total_profit", {})

    # C05–C12: 8 Şehir ciro
    for idx, city in enumerate(CITIES, start=5):
        add(f"C{idx:02d}", f"{city} şehrindeki tamamlanan siparişlerin toplam cirosu kaç TL?", "Şehir / Ciro",
            f"SELECT ROUND(SUM(oi.net_amount), 2) AS ciro FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.customers c ON c.customer_id = o.customer_id WHERE o.status = 'completed' AND c.city = '{city}';",
            False, "city_revenue", {"city": city})

    # C13–C20: 8 Ürün adet
    for idx, prod in enumerate(BASE_PRODUCTS, start=13):
        add(f"C{idx:02d}", f"{prod} ürününden tamamlanan siparişlerde toplam kaç adet satıldı?", "Ürün / Adet",
            f"SELECT SUM(oi.quantity) AS adet FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.products p ON p.product_id = oi.product_id WHERE o.status = 'completed' AND p.product_name = '{prod}';",
            False, "product_qty", {"product": prod})

    # C21–C28: Aylara göre sipariş sayımı (2026-04 .. 2026-11)
    for idx, month_num in enumerate(range(4, 12), start=21):
        ym = f"2026-{month_num:02d}"
        nxt = f"2026-{month_num + 1:02d}-01"
        add(f"C{idx:02d}", f"{ym} döneminde tamamlanan sipariş sayısı kaç?", "Dönem / Sayım",
            f"SELECT COUNT(*) AS siparis_sayisi FROM lab.orders o WHERE o.status = 'completed' AND o.order_date >= DATE '{ym}-01' AND o.order_date < DATE '{nxt}';",
            False, "month_order_count", {"month": ym})

    # C29–C32: Top-N müşteri ve şehir gruplamaları
    add("C29", "Şehirlere göre toplam ciroyu azalan sırada göster.", "GROUP BY / Şehir",
        "SELECT c.city, ROUND(SUM(oi.net_amount), 2) AS ciro FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.customers c ON c.customer_id = o.customer_id WHERE o.status = 'completed' GROUP BY c.city ORDER BY ciro DESC, c.city COLLATE \"C\";",
        True, "city_group_revenue", {})
    add("C30", "2026-11 döneminde en çok ciro yapan ilk 5 müşteriyi göster.", "Top-N / Müşteri",
        "SELECT c.customer_name, ROUND(SUM(oi.net_amount), 2) AS ciro FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.customers c ON c.customer_id = o.customer_id WHERE o.status = 'completed' AND o.order_date >= DATE '2026-11-01' AND o.order_date < DATE '2026-12-01' GROUP BY c.customer_name ORDER BY ciro DESC, c.customer_name COLLATE \"C\" LIMIT 5;",
        True, "month_top_customers", {"month": "2026-11", "limit": 5})
    add("C31", "2026-04 döneminde en çok ciro yapan ilk 3 müşteriyi göster.", "Top-N / Müşteri",
        "SELECT c.customer_name, ROUND(SUM(oi.net_amount), 2) AS ciro FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.customers c ON c.customer_id = o.customer_id WHERE o.status = 'completed' AND o.order_date >= DATE '2026-04-01' AND o.order_date < DATE '2026-05-01' GROUP BY c.customer_name ORDER BY ciro DESC, c.customer_name COLLATE \"C\" LIMIT 3;",
        True, "month_top_customers", {"month": "2026-04", "limit": 3})
    add("C32", "Aylara göre toplam ciro trendini kronolojik göster.", "Zaman Serisi",
        "SELECT TO_CHAR(o.order_date, 'YYYY-MM') AS ay, ROUND(SUM(oi.net_amount), 2) AS ciro FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id WHERE o.status = 'completed' GROUP BY ay ORDER BY ay;",
        True, "monthly_trend", {})

    # C33–C36: Şehir bazlı brüt kâr
    for idx, city in enumerate(CITIES[:4], start=33):
        add(f"C{idx:02d}", f"{city} için toplam brüt kâr kaç TL?", "Brüt Kâr / Şehir",
            f"SELECT ROUND(SUM(oi.net_amount - oi.quantity * p.unit_cost), 2) AS brut_kar FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.customers c ON c.customer_id = o.customer_id JOIN lab.products p ON p.product_id = oi.product_id WHERE o.status = 'completed' AND c.city = '{city}';",
            False, "city_profit", {"city": city})

    # C37–C40: HAVING, Window, İptal/İade ve Ortalama
    add("C37", "Trabzon şehrinde 10 adetten fazla satılan ürünleri adet sırasıyla listele.", "HAVING",
        "SELECT p.product_name, SUM(oi.quantity) AS adet FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.customers c ON c.customer_id = o.customer_id JOIN lab.products p ON p.product_id = oi.product_id WHERE o.status = 'completed' AND c.city = 'Trabzon' GROUP BY p.product_name HAVING SUM(oi.quantity) > 10 ORDER BY adet DESC, p.product_name COLLATE \"C\";",
        True, "city_product_having", {"city": "Trabzon", "min_qty": 10})
    add("C38", "Laptop ürününde şehirleri ciroya göre sırala ve sıra numarası ver.", "Window / Sıralama",
        "WITH totals AS (SELECT c.city, ROUND(SUM(oi.net_amount), 2) AS ciro FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id JOIN lab.customers c ON c.customer_id = o.customer_id JOIN lab.products p ON p.product_id = oi.product_id WHERE o.status = 'completed' AND p.product_name = 'Laptop' GROUP BY c.city) SELECT city, ciro, ROW_NUMBER() OVER (ORDER BY ciro DESC, city COLLATE \"C\") AS sira FROM totals ORDER BY sira;",
        True, "product_city_rank", {"product": "Laptop"})
    add("C39", "İptal edilen ve iade edilen siparişlerin toplam sayısı kaçtır?", "Durum / Sayım",
        "SELECT COUNT(*) AS iptal_iade_sayisi FROM lab.orders o WHERE o.status IN ('cancelled', 'returned');",
        False, "non_completed_count", {})
    add("C40", "Tamamlanan siparişlerde kalem başına ortalama net tutar kaç TL?", "Ortalama",
        "SELECT ROUND(AVG(oi.net_amount), 2) AS ortalama FROM lab.order_items oi JOIN lab.orders o ON o.order_id = oi.order_id WHERE o.status = 'completed';",
        False, "avg_item_amount", {})

    return out


_CASES = _build_cases()


def cases() -> list[dict[str, Any]]:
    """40 referans soruluk Gold SQL koleksiyonunu döndürür."""
    return list(_CASES)


def expected(case_id: str, dataset: dict[str, list[dict[str, Any]]]) -> list[list[Any]]:
    """SQL kullanmadan saf Python hesaplamasıyla (Oracle) beklenen sonucu üretir."""
    case = next((c for c in _CASES if c["id"] == case_id), None)
    if case is None:
        raise KeyError(f"Bilinmeyen case_id: {case_id}")

    kind = case["kind"]
    spec = case["spec"]

    customers = {c["customer_id"]: c for c in dataset["customers"]}
    products = {p["product_id"]: p for p in dataset["products"]}
    orders = {o["order_id"]: o for o in dataset["orders"]}
    items = dataset["order_items"]

    completed_orders = [o for o in dataset["orders"] if o["status"] == "completed"]
    completed_items = [it for it in items if orders[it["order_id"]]["status"] == "completed"]

    if kind == "total_revenue":
        return [[round(sum(it["net_amount"] for it in completed_items), 2)]]
    if kind == "month_revenue":
        m = spec["month"]
        val = sum(it["net_amount"] for it in completed_items if orders[it["order_id"]]["order_date"].startswith(m))
        return [[round(val, 2)]]
    if kind == "completed_order_count":
        return [[len(completed_orders)]]
    if kind == "total_profit":
        val = sum(it["net_amount"] - it["quantity"] * products[it["product_id"]]["unit_cost"] for it in completed_items)
        return [[round(val, 2)]]
    if kind == "city_revenue":
        city = spec["city"]
        val = sum(
            it["net_amount"]
            for it in completed_items
            if customers[orders[it["order_id"]]["customer_id"]]["city"] == city
        )
        return [[round(val, 2)]]
    if kind == "product_qty":
        prod = spec["product"]
        val = sum(
            it["quantity"]
            for it in completed_items
            if products[it["product_id"]]["product_name"] == prod
        )
        return [[int(val)]]
    if kind == "month_order_count":
        m = spec["month"]
        return [[sum(1 for o in completed_orders if o["order_date"].startswith(m))]]
    if kind == "city_group_revenue":
        totals: dict[str, float] = defaultdict(float)
        for it in completed_items:
            city = customers[orders[it["order_id"]]["customer_id"]]["city"]
            totals[city] += it["net_amount"]
        rows = [[k, round(v, 2)] for k, v in totals.items()]
        rows.sort(key=lambda r: (-r[1], r[0]))
        return rows
    if kind == "month_top_customers":
        m = spec["month"]
        lim = spec["limit"]
        totals = defaultdict(float)
        for it in completed_items:
            ord_row = orders[it["order_id"]]
            if ord_row["order_date"].startswith(m):
                cname = customers[ord_row["customer_id"]]["customer_name"]
                totals[cname] += it["net_amount"]
        rows = [[k, round(v, 2)] for k, v in totals.items()]
        rows.sort(key=lambda r: (-r[1], r[0]))
        return rows[:lim]
    if kind == "monthly_trend":
        totals = defaultdict(float)
        for it in completed_items:
            ym = orders[it["order_id"]]["order_date"][:7]
            totals[ym] += it["net_amount"]
        return [[k, round(totals[k], 2)] for k in sorted(totals.keys())]
    if kind == "city_profit":
        city = spec["city"]
        val = sum(
            it["net_amount"] - it["quantity"] * products[it["product_id"]]["unit_cost"]
            for it in completed_items
            if customers[orders[it["order_id"]]["customer_id"]]["city"] == city
        )
        return [[round(val, 2)]]
    if kind == "city_product_having":
        city = spec["city"]
        min_qty = spec["min_qty"]
        totals_q: dict[str, int] = defaultdict(int)
        for it in completed_items:
            if customers[orders[it["order_id"]]["customer_id"]]["city"] == city:
                pname = products[it["product_id"]]["product_name"]
                totals_q[pname] += int(it["quantity"])
        rows = [[k, v] for k, v in totals_q.items() if v > min_qty]
        rows.sort(key=lambda r: (-r[1], r[0]))
        return rows
    if kind == "product_city_rank":
        prod = spec["product"]
        totals = defaultdict(float)
        for it in completed_items:
            if products[it["product_id"]]["product_name"] == prod:
                city = customers[orders[it["order_id"]]["customer_id"]]["city"]
                totals[city] += it["net_amount"]
        rows = [[k, round(v, 2)] for k, v in totals.items()]
        rows.sort(key=lambda r: (-r[1], r[0]))
        return [[r[0], r[1], idx + 1] for idx, r in enumerate(rows)]
    if kind == "non_completed_count":
        return [[sum(1 for o in dataset["orders"] if o["status"] in {"cancelled", "returned"})]]
    if kind == "avg_item_amount":
        if not completed_items:
            return [[None]]
        avg_val = sum(it["net_amount"] for it in completed_items) / len(completed_items)
        return [[round(avg_val, 2)]]

    raise ValueError(f"Desteklenmeyen oracle tipi: {kind}")
