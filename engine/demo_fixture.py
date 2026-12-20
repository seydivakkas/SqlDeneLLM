"""Deterministik demo veri seti (`lab` şeması için 4 tablo)."""

from __future__ import annotations

from typing import Any


def build_demo_fixture() -> dict[str, list[dict[str, Any]]]:
    """4 tablolu lab şeması için deterministik gömülü demo veri seti üretir."""
    customers: list[dict[str, Any]] = [
        {"customer_id": 1, "customer_name": "Müşteri 01", "city": "Trabzon"},
        {"customer_id": 2, "customer_name": "Müşteri 02", "city": "Gaziantep"},
        {"customer_id": 3, "customer_name": "Müşteri 03", "city": "İstanbul"},
        {"customer_id": 4, "customer_name": "Müşteri 04", "city": "Ankara"},
        {"customer_id": 5, "customer_name": "Müşteri 05", "city": "İzmir"},
        {"customer_id": 6, "customer_name": "Müşteri 06", "city": "Bursa"},
        {"customer_id": 7, "customer_name": "Müşteri 07", "city": "Samsun"},
        {"customer_id": 8, "customer_name": "Müşteri 08", "city": "Erzurum"},
    ]
    products: list[dict[str, Any]] = [
        {"product_id": 1, "product_name": "Laptop", "unit_cost": 120.0},
        {"product_id": 2, "product_name": "Monitör", "unit_cost": 180.0},
        {"product_id": 3, "product_name": "Klavye", "unit_cost": 240.0},
        {"product_id": 4, "product_name": "Fare", "unit_cost": 300.0},
        {"product_id": 5, "product_name": "Kulaklık", "unit_cost": 360.0},
        {"product_id": 6, "product_name": "Tablet", "unit_cost": 420.0},
        {"product_id": 7, "product_name": "Yazıcı", "unit_cost": 480.0},
        {"product_id": 8, "product_name": "Disk", "unit_cost": 540.0},
    ]
    unit_prices = {1: 200.0, 2: 300.0, 3: 400.0, 4: 500.0, 5: 600.0, 6: 700.0, 7: 800.0, 8: 900.0}

    orders: list[dict[str, Any]] = []
    order_items: list[dict[str, Any]] = []
    order_id = 1
    item_id = 1

    for m_idx, month in enumerate(range(4, 12)):
        for c in customers:
            cid: int = c["customer_id"]
            for p in products:
                pid: int = p["product_id"]
                day = ((cid + pid - 2) % 15) + 1
                qty = ((m_idx * 2 + cid + pid - 1) % 7) + 1
                if (order_id % 13) == 0:
                    status = "cancelled"
                elif (order_id % 29) == 0:
                    status = "returned"
                else:
                    status = "completed"

                orders.append({
                    "order_id": order_id,
                    "customer_id": cid,
                    "order_date": f"2026-{month:02d}-{day:02d}",
                    "status": status,
                })
                order_items.append({
                    "item_id": item_id,
                    "order_id": order_id,
                    "product_id": pid,
                    "quantity": qty,
                    "net_amount": round(float(qty * unit_prices[pid]), 2),
                })
                order_id += 1
                item_id += 1

    return {
        "customers": customers,
        "products": products,
        "orders": orders,
        "order_items": order_items,
    }


DEMO_FIXTURE: dict[str, list[dict[str, Any]]] = build_demo_fixture()
