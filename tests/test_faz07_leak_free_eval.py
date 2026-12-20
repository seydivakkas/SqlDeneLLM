"""Faz 7 — Sızıntısız Çok Şemalı Benchmark, AST Sızıntı Kapısı ve Eval Metrik Testleri."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
import sqlglot

from scripts import check_benchmark_leakage as leak_gate
from scripts import run_eval

ROOT = Path(__file__).resolve().parent.parent
BENCHMARKS_DIR = ROOT / "benchmarks"
FEW_SHOT_PATH = ROOT / "data" / "few_shot.jsonl"


@pytest.mark.unit
def test_leakage_gate_passes_on_clean_multi_schema_benchmarks() -> None:
    exit_code = leak_gate.main([
        "--benchmarks-dir",
        str(BENCHMARKS_DIR),
        "--few-shot-path",
        str(FEW_SHOT_PATH),
    ])
    assert exit_code == 0


@pytest.mark.unit
def test_leakage_gate_fails_on_ast_template_or_question_overlap(tmp_path: Path) -> None:
    few_shots = leak_gate.load_few_shots(FEW_SHOT_PATH)
    assert few_shots
    sample = few_shots[0]

    # Alias/literal degistirilse bile AST sablonu ayni olan sızdırılmış sorgu
    leaked_suite = tmp_path / "schema_leaked"
    leaked_suite.mkdir(parents=True)
    leaked_cases = [
        {
            "id": "LEAK01",
            "schema": "lab",
            "category": "leak_test",
            "question": "Tamamen farklı görünen soru metni ama aynı AST şablonu",
            "gold_sql": sample["sql"],
            "ordered": False,
            "expect_clarification": False,
        }
    ]
    (leaked_suite / "gold_queries.json").write_text(
        json.dumps(leaked_cases, ensure_ascii=False),
        encoding="utf-8",
    )

    exit_code = leak_gate.main([
        "--benchmarks-dir",
        str(tmp_path),
        "--few-shot-path",
        str(FEW_SHOT_PATH),
    ])
    assert exit_code == 1


@pytest.mark.unit
def test_multi_schema_benchmarks_have_at_least_three_valid_schemas() -> None:
    suite_dirs = sorted(p for p in BENCHMARKS_DIR.iterdir() if p.is_dir())
    assert len(suite_dirs) >= 3

    distinct_schemas: set[str] = set()
    for suite_dir in suite_dirs:
        schema_sql = suite_dir / "schema.sql"
        seed_sql = suite_dir / "seed.sql"
        gold_file = suite_dir / "gold_queries.json"

        assert schema_sql.exists() and schema_sql.read_text(encoding="utf-8").strip()
        assert seed_sql.exists() and seed_sql.read_text(encoding="utf-8").strip()
        assert gold_file.exists()

        # DDL & seed SQLGlot ile hatasiz parse edilebilmeli
        ddl_stmts = sqlglot.parse(schema_sql.read_text(encoding="utf-8"), read="postgres")
        seed_stmts = sqlglot.parse(seed_sql.read_text(encoding="utf-8"), read="postgres")
        assert len([s for s in ddl_stmts if s is not None]) >= 2
        assert len([s for s in seed_stmts if s is not None]) >= 2

        cases = json.loads(gold_file.read_text(encoding="utf-8"))
        sql_cases = [c for c in cases if not c.get("expect_clarification")]
        clarify_cases = [c for c in cases if c.get("expect_clarification")]
        assert len(sql_cases) >= 8
        assert len(clarify_cases) >= 2

        for c in cases:
            distinct_schemas.add(str(c["schema"]))
            if not c.get("expect_clarification"):
                parsed = sqlglot.parse_one(c["gold_sql"], read="postgres")
                assert parsed is not None

    assert len(distinct_schemas) >= 3


@pytest.mark.unit
def test_run_eval_metrics_and_markdown_updater(tmp_path: Path) -> None:
    records = [
        {
            "expect_clarification": False,
            "asked_clarification": False,
            "ex_match": True,
            "em_match": True,
            "latency_ms": 100.0,
            "repair_attempted": False,
            "repair_recovered": False,
        },
        {
            "expect_clarification": False,
            "asked_clarification": False,
            "ex_match": True,
            "em_match": False,
            "latency_ms": 200.0,
            "repair_attempted": True,
            "repair_recovered": True,
        },
        {
            "expect_clarification": False,
            "asked_clarification": True,
            "ex_match": False,
            "em_match": False,
            "latency_ms": 300.0,
            "repair_attempted": True,
            "repair_recovered": False,
        },
        {
            "expect_clarification": True,
            "asked_clarification": True,
            "ex_match": False,
            "em_match": False,
            "latency_ms": 50.0,
            "repair_attempted": False,
            "repair_recovered": False,
        },
        {
            "expect_clarification": True,
            "asked_clarification": False,
            "ex_match": False,
            "em_match": False,
            "latency_ms": 150.0,
            "repair_attempted": False,
            "repair_recovered": False,
        },
    ]

    metrics = run_eval.compute_mode_metrics(records)
    assert metrics["EX"] == round(2 / 3, 4)
    assert metrics["EM"] == round(1 / 3, 4)
    assert metrics["latency_p50_ms"] == 150.0
    assert metrics["latency_p95_ms"] == 280.0
    assert metrics["repair_recovery_rate"] == 0.5
    assert metrics["false_clarify_rate"] == round(1 / 3, 4)
    assert metrics["missed_clarify_rate"] == 0.5

    assert run_eval.results_match([(Decimal("10.00"), "A"), (Decimal("5.50"), "B")], [(5.5, "B"), (10.0, "A")], ordered=False)
    assert not run_eval.results_match([(Decimal("10.00"), "A"), (Decimal("5.50"), "B")], [(5.5, "B"), (10.0, "A")], ordered=True)

    doc = tmp_path / "sample.md"
    doc.write_text(f"Başlık\n{run_eval.MARKER_START}\neski\n{run_eval.MARKER_END}\nSon", encoding="utf-8")
    assert run_eval.update_markdown_block(doc, "YENİ TABLO")
    content = doc.read_text(encoding="utf-8")
    assert "YENİ TABLO" in content
    assert "eski" not in content
