"""L0/L1 Şema Eşleme ve İlişki Doğrulama Motoru."""

from __future__ import annotations

from typing import Any

DEFAULT_COLUMN_MAPPINGS = [
    {"source": "ID / Müşteri_ID / Cari_No / customer_id", "target": "customers.customer_id", "type": "INTEGER"},
    {"source": "Müşteri_Adı / customer_name", "target": "customers.customer_name", "type": "TEXT"},
    {"source": "Şehir / city", "target": "customers.city", "type": "TEXT"},
    {"source": "Ürün_ID / Urun_ID / product_id", "target": "products.product_id", "type": "INTEGER"},
    {"source": "Ürün_Adı / product_name", "target": "products.product_name", "type": "TEXT"},
    {"source": "Maliyet / unit_cost", "target": "products.unit_cost", "type": "NUMERIC(12,2)"},
    {"source": "Siparis_ID / order_id", "target": "orders.order_id", "type": "INTEGER"},
    {"source": "Tarih / order_date", "target": "orders.order_date", "type": "DATE"},
    {"source": "Durum / status", "target": "orders.status", "type": "TEXT"},
    {"source": "Miktar / quantity", "target": "order_items.quantity", "type": "INTEGER"},
    {"source": "Tutar / Net_Tutar / net_amount", "target": "order_items.net_amount", "type": "NUMERIC(12,2)"},
]


def suggested_mappings() -> list[dict[str, str]]:
    """Önerilen kaynak-hedef sütun eşleştirmelerini döndürür."""
    return list(DEFAULT_COLUMN_MAPPINGS)


def validate_integrity(fixture: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Primary Key benzersizliğini ve 3 Foreign Key referans bütünlüğünü doğrular."""
    customers = fixture.get("customers", [])
    products = fixture.get("products", [])
    orders = fixture.get("orders", [])
    order_items = fixture.get("order_items", [])

    cust_ids = {c["customer_id"] for c in customers}
    prod_ids = {p["product_id"] for p in products}
    ord_ids = {o["order_id"] for o in orders}

    valid_ord_cust = sum(1 for o in orders if o["customer_id"] in cust_ids)
    valid_item_ord = sum(1 for i in order_items if i["order_id"] in ord_ids)
    valid_item_prod = sum(1 for i in order_items if i["product_id"] in prod_ids)

    return {
        "customers_pk_unique": f"{len(cust_ids)}/{len(customers)}",
        "products_pk_unique": f"{len(prod_ids)}/{len(products)}",
        "orders_pk_unique": f"{len(ord_ids)}/{len(orders)}",
        "orders_to_customers_fk": f"{valid_ord_cust}/{len(orders)}",
        "items_to_orders_fk": f"{valid_item_ord}/{len(order_items)}",
        "items_to_products_fk": f"{valid_item_prod}/{len(order_items)}",
        "all_valid": (
            len(cust_ids) == len(customers)
            and len(prod_ids) == len(products)
            and len(ord_ids) == len(orders)
            and valid_ord_cust == len(orders)
            and valid_item_ord == len(order_items)
            and valid_item_prod == len(order_items)
        ),
    }
