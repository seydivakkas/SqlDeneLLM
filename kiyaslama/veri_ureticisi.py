"""Sentetik veri üretici: 1.000 müşteri, 250 ürün, 14.000 sipariş, 35.000 kalem."""

from __future__ import annotations

import csv
import random
from pathlib import Path
from typing import Any

CITIES = ["Trabzon", "Gaziantep", "İstanbul", "Ankara", "İzmir", "Bursa", "Samsun", "Erzurum"]
BASE_PRODUCTS = ["Laptop", "Monitör", "Klavye", "Fare", "Kulaklık", "Tablet", "Yazıcı", "Disk"]


def generate(seed: int = 42, scale: float = 1.0) -> dict[str, list[dict[str, Any]]]:
    """İzole laboratuvar için sentetik satış verisi üretir (tam ölçekte 50.250 kayıt)."""
    rng = random.Random(seed)
    n_customers = max(8, int(round(1000 * scale)))
    n_products = max(8, int(round(250 * scale)))
    n_orders = max(40, int(round(14000 * scale)))
    n_items = max(80, int(round(35000 * scale)))

    customers = [
        {
            "customer_id": i,
            "customer_name": f"Müşteri {i:04d}",
            "city": CITIES[(i - 1) % len(CITIES)],
        }
        for i in range(1, n_customers + 1)
    ]

    products = []
    unit_prices: dict[int, float] = {}
    for i in range(1, n_products + 1):
        base_name = BASE_PRODUCTS[(i - 1) % len(BASE_PRODUCTS)]
        name = base_name if i <= len(BASE_PRODUCTS) else f"{base_name} #{i}"
        cost = round(120.0 + ((i - 1) % 8) * 60.0, 2)
        products.append({
            "product_id": i,
            "product_name": name,
            "unit_cost": cost,
        })
        unit_prices[i] = round(cost * 1.65, 2)

    statuses = ["completed"] * 8 + ["cancelled", "returned"]
    orders = []
    for oid in range(1, n_orders + 1):
        month = rng.randint(4, 11)
        day = rng.randint(1, 28)
        orders.append({
            "order_id": oid,
            "customer_id": rng.randint(1, n_customers),
            "order_date": f"2026-{month:02d}-{day:02d}",
            "status": rng.choice(statuses),
        })

    order_items = []
    for iid in range(1, n_items + 1):
        oid = ((iid - 1) % n_orders) + 1 if iid <= n_orders else rng.randint(1, n_orders)
        pid = rng.randint(1, n_products)
        qty = rng.randint(1, 7)
        order_items.append({
            "item_id": iid,
            "order_id": oid,
            "product_id": pid,
            "quantity": qty,
            "net_amount": round(qty * unit_prices[pid], 2),
        })

    return {
        "customers": customers,
        "products": products,
        "orders": orders,
        "order_items": order_items,
    }


def export(dataset: dict[str, list[dict[str, Any]]], out_dir: str | Path) -> dict[str, Path]:
    """Üretilen sentetik tabloları CSV dosyalarına yazar."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}
    for tname, rows in dataset.items():
        path = out / f"{tname}.csv"
        if rows:
            cols = list(rows[0].keys())
            with path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=cols)
                writer.writeheader()
                writer.writerows(rows)
        else:
            path.write_text("", encoding="utf-8")
        written[tname] = path
    return written


def load(dataset: dict[str, list[dict[str, Any]]], dsn: str) -> None:
    """Sentetik veriyi YALNIZCA izole lab şemasına yükler (tabloları TRUNCATE eder)."""
    import psycopg

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE lab.order_items, lab.orders, lab.products, lab.customers;")
            cur.executemany(
                "INSERT INTO lab.customers (customer_id, customer_name, city) VALUES (%(customer_id)s, %(customer_name)s, %(city)s)",
                dataset["customers"],
            )
            cur.executemany(
                "INSERT INTO lab.products (product_id, product_name, unit_cost) VALUES (%(product_id)s, %(product_name)s, %(unit_cost)s)",
                dataset["products"],
            )
            cur.executemany(
                "INSERT INTO lab.orders (order_id, customer_id, order_date, status) VALUES (%(order_id)s, %(customer_id)s, %(order_date)s, %(status)s)",
                dataset["orders"],
            )
            cur.executemany(
                "INSERT INTO lab.order_items (item_id, order_id, product_id, quantity, net_amount) VALUES (%(item_id)s, %(order_id)s, %(product_id)s, %(quantity)s, %(net_amount)s)",
                dataset["order_items"],
            )
        conn.commit()
