"""MeMo eğitim, doğrulama ve test veri ayrımı (300/60/100) testleri."""

from sqldene import bellek_yonetimi as management, yansima_uretimi as reflection


def test_reflection_splits_sizes_and_zero_leakage() -> None:
    data = reflection.splits(seed=42)
    assert len(data["train"]) == 300
    assert len(data["dev"]) == 60
    assert len(data["test"]) == 100

    q_train = {r["question"] for r in data["train"]}
    q_dev = {r["question"] for r in data["dev"]}
    q_test = {r["question"] for r in data["test"]}

    assert len(q_train & q_dev) == 0
    assert len(q_train & q_test) == 0
    assert len(q_dev & q_test) == 0


def test_memory_status_structure() -> None:
    st = management.memory_status()
    assert "adapter_ready" in st
    assert "qa_report_matches_adapter" in st
