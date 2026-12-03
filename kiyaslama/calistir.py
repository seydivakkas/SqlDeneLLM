"""Benchmark deney yöneticisi: E0 (Qwen), E1 (Qwen+RAG), E2 (Qwen+RAG+MeMo)."""

from __future__ import annotations

import argparse
from decimal import Decimal
from pathlib import Path
from typing import Any

from kiyaslama import senaryolar_40 as cases, veri_ureticisi as data_factory, tani as diagnostics, rapor as report
from sqldene import calisma_zamani as runtime
from sqldene.veri_yukleme import yukleyici as loader

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = ROOT_DIR / "outputs" / "benchmark"


def _canon(val: Any) -> Any:
    if isinstance(val, Decimal):
        return round(float(val), 2)
    if isinstance(val, (int, float)):
        return round(float(val), 2)
    if isinstance(val, str):
        s = val.strip()
        try:
            return round(float(s), 2)
        except ValueError:
            return s
    return val


def equal(pred_rows: list[list[Any]], gold_rows: list[list[Any]], ordered: bool = False) -> bool:
    """Tahmin edilen sonuç satırlarını referans satırlarla karşılaştırır (sıralama duyarlılığı dahil)."""
    norm_pred = [tuple(_canon(c) for c in r) for r in pred_rows]
    norm_gold = [tuple(_canon(c) for c in r) for r in gold_rows]
    if ordered:
        return norm_pred == norm_gold
    return sorted(norm_pred, key=str) == sorted(norm_gold, key=str)


def main(
    modes: tuple[str, ...] = ("E0", "E1", "E2"),
    scale: float = 0.05,
    dsn: str | None = None,
    admin_dsn: str | None = None,
    allow_demo: bool = True,
    output_dir: str | Path | None = None,
    model: str | None = None,
    restore_demo_after: bool = True,
) -> dict[str, Any]:
    """Sentetik veri üzerinde E0/E1/E2 deneylerini çalıştırır (Oracle ile aynı veride yürütür)."""
    dataset = data_factory.generate(seed=42, scale=scale)
    all_cases = cases.cases()
    summary_modes: dict[str, Any] = {}
    all_records: list[dict[str, Any]] = []

    pg_live = runtime.check_services(dsn=dsn)["postgres"]
    if pg_live:
        data_factory.load(dataset, admin_dsn or loader.DEFAULT_ADMIN_DSN)
    elif not allow_demo:
        raise runtime.DatabaseUnavailableError("Benchmark için PostgreSQL erişilemiyor.")

    try:
        cat = runtime.live_catalog(dsn=dsn, schema="lab")
        for mode in modes:
            passed = 0
            for item in all_cases:
                oracle_rows = cases.expected(item["id"], dataset)
                gen = runtime.generate_checked(
                    item["question"],
                    mode=mode,
                    catalog_data=cat,
                    model=model,
                    auto_repair=False,
                )
                if gen.get("status") != "SQL_READY":
                    cat_err = diagnostics.category(gen.get("route", "model"), gen.get("reason", gen.get("error", "")))
                    all_records.append({
                        "mode": mode,
                        "id": item["id"],
                        "status": "FAIL",
                        "error_category": cat_err,
                    })
                    continue

                try:
                    if pg_live:
                        exec_res = runtime.execute(gen["sql"], dsn=dsn, allow_demo=False, catalog_data=cat)
                    else:
                        exec_res = runtime.execute_demo_sqlite(gen["sql"], fixture=dataset)
                    ok = equal(exec_res["rows"], oracle_rows, ordered=item.get("ordered", False))
                except Exception as exc:
                    ok = False
                    cat_err = diagnostics.category("execute", str(exc))
                    all_records.append({"mode": mode, "id": item["id"], "status": "FAIL", "error_category": cat_err})
                    continue

                if ok:
                    passed += 1
                all_records.append({
                    "mode": mode,
                    "id": item["id"],
                    "status": "PASS" if ok else "FAIL",
                    "error_category": None if ok else "semantic_mismatch",
                })

            summary_modes[mode] = {
                "passed": passed,
                "total": len(all_cases),
                "accuracy": round(passed / max(1, len(all_cases)), 4),
            }
    finally:
        if pg_live and restore_demo_after:
            try:
                loader.sync_demo_fixture_to_postgres(admin_dsn or loader.DEFAULT_ADMIN_DSN)
            except Exception:
                pass

    payload = {
        "total_cases": len(all_cases),
        "distributions": 2,
        "model": model or runtime.DEFAULT_MODEL,
        "data_source": "POSTGRESQL_SYNCED" if pg_live else "SQLITE_RO_SYNCED",
        "modes": summary_modes,
        "records": all_records,
    }
    out = Path(output_dir) if output_dir is not None else OUTPUTS_DIR
    report.write_reports(payload, out)
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SqlDeneLLM Benchmark")
    parser.add_argument("--scale", type=float, default=0.05)
    args = parser.parse_args()
    res = main(scale=args.scale)
    print(res["modes"])
