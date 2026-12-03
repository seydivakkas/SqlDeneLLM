"""Sentetik veri üretici ve 40 Gold SQL vs Python Oracle tutarlılık testleri."""

from kiyaslama import senaryolar_40 as cases, veri_ureticisi as data_factory, calistir as run
from sqldene import calisma_zamani as runtime


def test_data_factory_scale_counts() -> None:
    ds = data_factory.generate(seed=42, scale=0.1)
    assert len(ds["customers"]) == 100
    assert len(ds["products"]) == 25
    assert len(ds["orders"]) == 1400
    assert len(ds["order_items"]) == 3500


def test_all_40_gold_sql_match_python_oracle() -> None:
    ds = data_factory.generate(seed=42, scale=0.05)
    all_cases = cases.cases()
    assert len(all_cases) == 40

    for item in all_cases:
        val = runtime.validate(item["gold_sql"])
        assert val["valid"] is True, f"{item['id']} geçersiz: {val['error']}"

        exec_res = runtime.execute_demo_sqlite(item["gold_sql"], fixture=ds)
        oracle_rows = cases.expected(item["id"], ds)
        assert run.equal(exec_res["rows"], oracle_rows, ordered=item["ordered"]), (
            f"{item['id']} Oracle uyuşmazlığı: sql={exec_res['rows']} vs oracle={oracle_rows}"
        )
