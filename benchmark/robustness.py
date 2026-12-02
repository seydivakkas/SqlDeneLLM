"""12 farklı Türkçe soru varyantı üreten sağlamlık (robustness) modülü."""

from __future__ import annotations

from typing import Any


def variants(base_cases: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Referans SQL mantığını koruyarak 12 Türkçe ifade varyantı oluşturur."""
    base_ciro_sql = (
        "SELECT SUM(oi.net_amount) AS ciro "
        "FROM lab.order_items oi "
        "JOIN lab.orders o ON o.order_id = oi.order_id "
        "WHERE o.status = 'completed' "
        "AND o.order_date >= DATE '2026-11-01' AND o.order_date < DATE '2026-12-01';"
    )
    base_city_sql = (
        "SELECT SUM(oi.net_amount) AS ciro "
        "FROM lab.order_items oi "
        "JOIN lab.orders o ON o.order_id = oi.order_id "
        "JOIN lab.customers c ON c.customer_id = o.customer_id "
        "WHERE o.status = 'completed' AND c.city = 'Trabzon';"
    )
    base_prod_sql = (
        "SELECT SUM(oi.quantity) AS adet "
        "FROM lab.order_items oi "
        "JOIN lab.orders o ON o.order_id = oi.order_id "
        "JOIN lab.products p ON p.product_id = oi.product_id "
        "WHERE o.status = 'completed' AND p.product_name = 'Laptop';"
    )

    items = [
        ("V01", "Kasım 2026 ayının toplam cirosu nedir?", base_ciro_sql, "C02"),
        ("V02", "2026 Kasım döneminin net satış hasılatı ne kadar?", base_ciro_sql, "C02"),
        ("V03", "Kasım ayı tamamlanan sipariş geliri kaç TL?", base_ciro_sql, "C02"),
        ("V04", "2026-11 periyodundaki net satış tutarımız nedir?", base_ciro_sql, "C02"),
        ("V05", "Trabzon ilindeki müşterilerin toplam cirosu kaç TL?", base_city_sql, "C05"),
        ("V06", "Trabzon lokasyonunun net satış hasılatı nedir?", base_city_sql, "C05"),
        ("V07", "Trabzon şehrinden elde edilen toplam gelir ne kadar?", base_city_sql, "C05"),
        ("V08", "Trabzon bölgesinde tamamlanan sipariş tutarı nedir?", base_city_sql, "C05"),
        ("V09", "Laptop ürününden toplam kaç adet satılmıştır?", base_prod_sql, "C13"),
        ("V10", "Satılan Laptop miktarı toplamda ne kadar?", base_prod_sql, "C13"),
        ("V11", "Laptop satış adedini getir.", base_prod_sql, "C13"),
        ("V12", "Tamamlanan siparişlerdeki Laptop adedi kaçtır?", base_prod_sql, "C13"),
    ]
    return [
        {
            "id": vid,
            "question": q,
            "gold_sql": sql,
            "base_case_id": ref_id,
        }
        for vid, q, sql, ref_id in items
    ]
