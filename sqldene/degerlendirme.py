"""Temel 3 soruluk değerlendirme motoru (data/eval.json)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqldene import bilgi_tabani as knowledge, calisma_zamani as runtime


def _norm_val(val: Any) -> Any:
    if isinstance(val, Decimal):
        return round(float(val), 4)
    if isinstance(val, float):
        return round(val, 4)
    if isinstance(val, int):
        return round(float(val), 4)
    if isinstance(val, str):
        stripped = val.strip()
        try:
            return round(float(stripped), 4)
        except ValueError:
            return stripped
    return val


def normalize(rows: list[list[Any]] | list[tuple[Any, ...]]) -> list[tuple[Any, ...]]:
    """Sorgu sonuç satırlarını sayısal eşdeğerlik (100 vs 100.00) için normalize eder."""
    return [tuple(_norm_val(cell) for cell in row) for row in rows]


def main(mode: str = "E1", allow_demo: bool = True) -> list[dict[str, Any]]:
    """data/eval.json içindeki 3 temel soruyu çalıştırır ve referans SQL ile karşılaştırır."""
    eval_cases = knowledge.load_json("eval.json")
    results: list[dict[str, Any]] = []

    for item in eval_cases:
        ref_exec = runtime.execute(item["reference_sql"], allow_demo=allow_demo)
        ref_norm = normalize(ref_exec.get("rows", []))

        gen = runtime.generate_checked(item["question"], mode=mode)
        if gen.get("status") != "SQL_READY":
            results.append({
                "id": item["id"],
                "passed": False,
                "status": gen.get("status"),
                "error": gen.get("error", ""),
            })
            continue

        try:
            pred_exec = runtime.execute(gen["sql"], allow_demo=allow_demo)
        except runtime.QueryExecutionError as exc:
            results.append({"id": item["id"], "passed": False, "status": "EXEC_ERROR", "error": str(exc)})
            continue
        pred_norm = normalize(pred_exec.get("rows", []))
        results.append({
            "id": item["id"],
            "passed": pred_norm == ref_norm,
            "status": "PASS" if pred_norm == ref_norm else "FAIL",
            "pred_rows": pred_norm,
            "ref_rows": ref_norm,
        })
    return results
