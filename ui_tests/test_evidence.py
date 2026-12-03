"""Benchmark kanıt raporu okuma ve özetleme (ui/evidence.py) testleri."""

from pathlib import Path

from kiyaslama import rapor as report
from arayuz import kanit as evidence


def test_evidence_parse_and_summary(tmp_path: Path) -> None:
    sample = {
        "total_cases": 40,
        "distributions": 2,
        "modes": {
            "E0": {"passed": 20, "total": 40, "accuracy": 0.5},
            "E1": {"passed": 32, "total": 40, "accuracy": 0.8},
            "E2": {"passed": 36, "total": 40, "accuracy": 0.9},
        },
        "records": [],
    }
    report.write_reports(sample, tmp_path / "benchmark")
    loaded = evidence.load_local(tmp_path)
    assert loaded is not None
    parsed = evidence.parse_report(loaded)
    summed = evidence.summary(parsed)
    assert summed["modes"]["E1"]["failed"] == 8
    assert summed["modes"]["E2"]["accuracy"] == 0.9
