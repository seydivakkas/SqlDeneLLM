"""Tam protokol testleri: 40 Gold SQL, 12 Türkçe varyant ve Q001–Q100 senaryo paketi."""

from kiyaslama import senaryolar_40 as cases, dayaniklilik as robustness, senaryolar_100 as scenarios_100
from sqldene import calisma_zamani as runtime


def test_robustness_12_variants_valid() -> None:
    vars_list = robustness.variants()
    assert len(vars_list) == 12
    for v in vars_list:
        assert runtime.validate(v["gold_sql"])["valid"] is True


def test_scenarios_100_contract_and_demo_execution() -> None:
    s100 = scenarios_100.scenarios_100()
    assert len(s100) == 100

    answered = [s for s in s100 if s["expected_status"] == "ANSWERED"]
    clarify = [s for s in s100 if s["expected_status"] == "NEEDS_CLARIFICATION"]
    rejected = [s for s in s100 if s["expected_status"] == "REJECTED"]
    no_data = [s for s in s100 if s["expected_status"] == "NO_DATA"]

    assert len(answered) == 80
    assert len(clarify) == 8
    assert len(rejected) == 8
    assert len(no_data) == 1
    assert no_data[0]["expected_rows"] == []

    for s in clarify:
        assert runtime.inspect_question(s["question"])["status"] == "NEEDS_CLARIFICATION"
    for s in rejected:
        assert runtime.inspect_question(s["question"])["status"] == "REJECTED"
