"""Benchmark kanıt raporlarını arayüz için okuma ve özetleme modülü."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = ROOT_DIR / "outputs"


def parse_report(data: dict[str, Any] | str) -> dict[str, Any]:
    """Yüklenen benchmark JSON raporunu doğrular ve ayrıştırır."""
    payload = json.loads(data) if isinstance(data, str) else dict(data)
    if "modes" not in payload and "records" not in payload:
        raise ValueError("Geçersiz benchmark raporu: 'modes' veya 'records' alanı eksik.")
    return payload


def summary(report: dict[str, Any]) -> dict[str, Any]:
    """Rapordaki mod bazlı doğru, yanlış ve doğruluk oranı özetini hesaplar."""
    modes_summary: dict[str, dict[str, Any]] = {}
    for mode, info in report.get("modes", {}).items():
        total = int(info.get("total", 0))
        passed = int(info.get("passed", 0))
        failed = max(0, total - passed)
        acc = round(passed / total, 4) if total > 0 else 0.0
        modes_summary[mode] = {
            "passed": passed,
            "failed": failed,
            "total": total,
            "accuracy": acc,
        }
    return {
        "total_cases": report.get("total_cases", 0),
        "distributions": report.get("distributions", 1),
        "modes": modes_summary,
    }


def load_local(base_dir: str | Path | None = None) -> dict[str, Any] | None:
    """Yerel outputs/benchmark/summary.json dosyasını okur; yoksa None döndürür."""
    root = Path(base_dir) if base_dir is not None else OUTPUTS_DIR
    candidates = [
        root / "benchmark" / "summary.json",
        root / "summary.json",
    ]
    for path in candidates:
        if path.exists():
            try:
                return parse_report(path.read_text(encoding="utf-8"))
            except (OSError, ValueError, KeyError, TypeError):
                return None
    return None
