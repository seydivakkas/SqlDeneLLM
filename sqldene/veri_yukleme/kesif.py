"""L0 Dosya Keşfi: Yerel klasör veya gömülü örnek Şirket_Verileri/ ağacını tarar."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from sqldene import calisma_zamani as runtime

SUPPORTED_EXTENSIONS = {".csv", ".tsv", ".xlsx", ".json", ".jsonl"}


def discover_directory(directory: str | Path) -> list[dict[str, Any]]:
    """Gerçek bir yerel klasördeki desteklenen veri dosyalarını tarar."""
    root = Path(directory)
    if not root.exists() or not root.is_dir():
        return []

    found: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        ext = path.suffix.lower()
        cols: list[str] = []
        rows: list[list[Any]] = []
        try:
            if ext in {".csv", ".tsv"}:
                sep = "\t" if ext == ".tsv" else ","
                with path.open("r", encoding="utf-8", errors="replace") as f:
                    reader = csv.reader(f, delimiter=sep)
                    data = list(reader)
                    if data:
                        cols = data[0]
                        rows = data[1:]
            elif ext == ".json":
                payload = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(payload, list) and payload and isinstance(payload[0], dict):
                    cols = list(payload[0].keys())
                    rows = [[item.get(c) for c in cols] for item in payload]
            elif ext == ".jsonl":
                items = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
                if items:
                    cols = list(items[0].keys())
                    rows = [[item.get(c) for c in cols] for item in items]
            elif ext == ".xlsx":
                import openpyxl

                wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
                ws = wb.active
                data = list(ws.iter_rows(values_only=True))
                if data:
                    cols = [str(c or "") for c in data[0]]
                    rows = [list(r) for r in data[1:]]
        except (OSError, ValueError, KeyError, RuntimeError):
            cols, rows = [], []

        found.append({
            "path": str(path.relative_to(root)).replace("\\", "/"),
            "ext": ext.lstrip(".").upper(),
            "table_hint": path.stem.lower(),
            "cols": cols,
            "rows": rows,
            "row_count": len(rows),
        })
    return found


def sample_company_files() -> list[dict[str, Any]]:
    """HTML prototipindeki Şirket_Verileri/ örnek klasörünü DEMO_FIXTURE üzerinden üretir."""
    fixture = runtime.DEMO_FIXTURE
    orders_by_id = {o["order_id"]: o for o in fixture["orders"]}
    months = sorted({o["order_date"][:7] for o in fixture["orders"]})
    files: list[dict[str, Any]] = []

    for idx, ym in enumerate(months):
        is_csv = idx % 2 == 1
        ext = "CSV" if is_csv else "XLSX"
        cols = (
            ["Siparis_ID", "Tarih", "Cari_No", "Urun_ID", "Miktar", "Tutar", "Durum"]
            if is_csv
            else ["order_id", "order_date", "customer_id", "product_id", "quantity", "net_amount", "status"]
        )
        rows: list[list[Any]] = []
        for item in fixture["order_items"]:
            ord_row = orders_by_id[item["order_id"]]
            if ord_row["order_date"].startswith(ym):
                rows.append([
                    ord_row["order_id"],
                    ord_row["order_date"],
                    ord_row["customer_id"],
                    item["product_id"],
                    item["quantity"],
                    item["net_amount"],
                    ord_row["status"],
                ])
        files.append({
            "path": f"Satışlar/{ym}.{ext.lower()}",
            "ext": ext,
            "table_hint": "orders_joined",
            "cols": cols,
            "rows": rows,
            "row_count": len(rows),
        })

    cust_rows = [
        [c["customer_id"], c["customer_name"], f" {c['city']} " if i == 0 else c["city"]]
        for i, c in enumerate(fixture["customers"])
    ]
    files.append({
        "path": "Müşteriler/Musteriler.xlsx",
        "ext": "XLSX",
        "table_hint": "customers",
        "cols": ["ID", "Müşteri_Adı", "Şehir"],
        "rows": cust_rows,
        "row_count": len(cust_rows),
    })

    prod_rows = [[p["product_id"], p["product_name"], p["unit_cost"]] for p in fixture["products"]]
    files.append({
        "path": "Ürünler/Urunler.json",
        "ext": "JSON",
        "table_hint": "products",
        "cols": ["product_id", "product_name", "unit_cost"],
        "rows": prod_rows,
        "row_count": len(prod_rows),
    })
    return files
