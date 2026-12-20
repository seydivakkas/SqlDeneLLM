"""Benchmark deney yöneticisi: E0 (Qwen), E1 (Qwen+RAG); E2 (MeMo) yalnızca opsiyonel/deneysel."""

from __future__ import annotations

import argparse
from decimal import Decimal
from pathlib import Path
from typing import Any

from kiyaslama import senaryolar_40 as cases, veri_ureticisi as data_factory, tani as diagnostics, rapor as report
from sqldene import bellek as memory, calisma_zamani as runtime, sizinti_analizi as leakage
from sqldene.veri_yukleme import yukleyici as loader
from sqldene.yapilandirma import get_admin_dsn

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
    modes: tuple[str, ...] = ("E0", "E1"),
    scale: float = 0.05,
    dsn: str | None = None,
    admin_dsn: str | None = None,
    allow_demo: bool = True,
    output_dir: str | Path | None = None,
    model: str | None = None,
    restore_demo_after: bool = True,
) -> dict[str, Any]:
    """Sentetik veri üzerinde ana modları (E0/E1; opsiyonel E2 deneysel) çalıştırır (Oracle ile aynı veride yürütür)."""
    dataset = data_factory.generate(seed=42, scale=scale)
    all_cases = cases.cases()
    leak_report = leakage.benchmark_sizinti_raporu(cases=all_cases)
    overlap_ids = set(leak_report.get("cakisan_id_listesi") or [])
    memo_info = memory.durum_ozeti(schema_name="lab")
    summary_modes: dict[str, Any] = {}
    all_records: list[dict[str, Any]] = []

    pg_live = runtime.check_services(dsn=dsn)["postgres"]
    if pg_live:
        data_factory.load(dataset, get_admin_dsn(admin_dsn))
    elif not allow_demo:
        raise runtime.DatabaseUnavailableError("Benchmark için PostgreSQL erişilemiyor.")

    try:
        cat = runtime.live_catalog(dsn=dsn, schema="lab")
        for mode in modes:
            passed = 0
            clean_passed = 0
            clean_total = 0
            overlap_passed = 0
            overlap_total = 0
            mode_up = str(mode or "E1").upper()
            memo_fallback = mode_up == "E2" and not bool(memo_info.get("ready"))

            for item in all_cases:
                is_clean = item["id"] not in overlap_ids
                if is_clean:
                    clean_total += 1
                else:
                    overlap_total += 1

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
                        "clean_case": is_clean,
                        "status": "FAIL",
                        "error_category": cat_err,
                    })
                    continue

                try:
                    v_sql = runtime.validate_sql(gen["sql"], catalog_data=cat)
                    if pg_live:
                        exec_res = runtime.execute(v_sql, dsn=dsn, allow_demo=False, catalog_data=cat)
                    else:
                        exec_res = runtime.execute_demo_sqlite(v_sql, fixture=dataset)
                    ok = equal(exec_res["rows"], oracle_rows, ordered=item.get("ordered", False))
                except Exception as exc:
                    ok = False
                    cat_err = diagnostics.category("execute", str(exc))
                    all_records.append({
                        "mode": mode,
                        "id": item["id"],
                        "clean_case": is_clean,
                        "status": "FAIL",
                        "error_category": cat_err,
                    })
                    continue

                if ok:
                    passed += 1
                    if is_clean:
                        clean_passed += 1
                    else:
                        overlap_passed += 1
                all_records.append({
                    "mode": mode,
                    "id": item["id"],
                    "clean_case": is_clean,
                    "status": "PASS" if ok else "FAIL",
                    "error_category": None if ok else "semantic_mismatch",
                })

            summary_modes[mode] = {
                "passed": passed,
                "total": len(all_cases),
                "accuracy": round(passed / max(1, len(all_cases)), 4),
                "clean_passed": clean_passed,
                "clean_total": clean_total,
                "clean_accuracy": round(clean_passed / max(1, clean_total), 4),
                "overlap_passed": overlap_passed,
                "overlap_total": overlap_total,
                "overlap_accuracy": round(overlap_passed / max(1, overlap_total), 4),
                "memo_fallback": memo_fallback,
                "memo_status": memo_info.get("memo_status") if mode_up == "E2" else None,
            }
    finally:
        if pg_live and restore_demo_after:
            try:
                loader.sync_demo_fixture_to_postgres(get_admin_dsn(admin_dsn))
            except Exception:
                pass

    payload = {
        "total_cases": len(all_cases),
        "distributions": 2,
        "model": model or runtime.DEFAULT_MODEL,
        "data_source": "POSTGRESQL_SYNCED" if pg_live else "SQLITE_RO_SYNCED",
        "leakage_summary": {
            "temiz_sayisi": leak_report.get("temiz_sayisi", 0),
            "cakisan_sayisi": leak_report.get("cakisan_sayisi", 0),
        },
        "memo_status": memo_info.get("memo_status"),
        "modes": summary_modes,
        "records": all_records,
    }
    out = Path(output_dir) if output_dir is not None else OUTPUTS_DIR
    report.write_reports(payload, out)
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SqlDeneLLM Benchmark")
    parser.add_argument("--scale", type=float, default=0.05)
    parser.add_argument(
        "--include-experimental-memo",
        action="store_true",
        help="Opsiyonel/deneysel E2 (MeMo) modunu kıyaslamaya dahil et.",
    )
    args = parser.parse_args()
    selected_modes: tuple[str, ...] = ("E0", "E1", "E2") if args.include_experimental_memo else ("E0", "E1")
    res = main(modes=selected_modes, scale=args.scale)
    print(res["modes"])
