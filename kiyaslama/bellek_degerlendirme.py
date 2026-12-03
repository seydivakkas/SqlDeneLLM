"""MeMo QA değerlendirme motoru: 100 test sorusu üzerinde hatırlama doğruluğunu ölçer."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from sqldene import bilgi_tabani as knowledge, bellek_yonetimi as management, bellek as memory

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = ROOT_DIR / "outputs"


def evaluate_memo(
    test_path: str | Path | None = None,
    device: str = "cpu",
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """100 test sorusunu MeMo adapter'ına gönderir ve normalize metin eşitliğiyle puanlar."""
    t_path = Path(test_path) if test_path is not None else OUTPUTS_DIR / "reflection_test.jsonl"
    if not t_path.exists():
        raise FileNotFoundError(f"Test dosyası bulunamadı: {t_path}")

    records = [
        json.loads(line)
        for line in t_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    status = management.memory_status()
    results: list[dict[str, Any]] = []
    passed = 0

    for rec in records:
        res = memory.recall(rec["question"], device=device)
        pred = res.get("answer", "")
        is_match = bool(res.get("available")) and knowledge.normalized(pred) == knowledge.normalized(rec["answer"])
        if is_match:
            passed += 1
        results.append({
            "id": rec["id"],
            "rule_id": rec["rule_id"],
            "question": rec["question"],
            "expected": rec["answer"],
            "predicted": pred,
            "passed": is_match,
        })

    accuracy = round(passed / max(1, len(records)), 4)
    report = {
        "total": len(records),
        "passed": passed,
        "accuracy": accuracy,
        "adapter_digest": status.get("adapter_digest"),
        "results": results,
    }

    out = Path(output_dir) if output_dir is not None else OUTPUTS_DIR / "memo"
    out.mkdir(parents=True, exist_ok=True)
    (out / "qa_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="MeMo 100 Soruluk QA Değerlendirmesi")
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    args = parser.parse_args()
    res = evaluate_memo(device=args.device)
    print(json.dumps({"total": res["total"], "passed": res["passed"], "accuracy": res["accuracy"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
