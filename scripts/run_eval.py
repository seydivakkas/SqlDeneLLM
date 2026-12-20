"""Sızıntısız Çok Şemalı Canlı Benchmark ve Bilimsel Ölçüm Aracı (Faz 7).

Çalışan her mod (`E0` baseline, `E1` hybrid RAG, opsiyonel `E1+graph`) için tekrarlı koşum
yapar ve aşağıdaki metrikleri JSON + Markdown rapor olarak üretir:
  - EX (Execution Accuracy — gerçek PostgreSQL çıktısı eşleşmesi)
  - EM (Exact / AST Match)
  - latency p50 / p95 (ms)
  - repair recovery rate
  - false-clarify rate & missed-clarify rate

Canlı Ollama veya PostgreSQL erişilemiyorsa sahte/tahmini değer üretmez; açıkça `OLCULMEDI`
raporlar ve `--update-docs` verildiğinde belge şablonlarını dürüst biçimde günceller.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import sqlglot

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.check_benchmark_leakage import (  # noqa: E402
    check_leakage,
    load_benchmark_cases,
    load_few_shots,
)
from sqldene import sorgu_orkestratoru as orchestrator  # noqa: E402
from sqldene.yapilandirma import ConfigurationError, get_admin_dsn, get_reader_dsn  # noqa: E402

MARKER_START = "<!-- EVAL_RESULTS:START -->"
MARKER_END = "<!-- EVAL_RESULTS:END -->"

DEFAULT_DOC_TARGETS = [
    ROOT / "docs" / "denetim" / "NIHAI_POC_KABUL_RAPORU.md",
    ROOT / "README.md",
]


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(float(ordered[0]), 2)
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return round(float(ordered[low]), 2)
    weight = rank - low
    return round(float(ordered[low] * (1.0 - weight) + ordered[high] * weight), 2)


def _canonical_ast_sql(sql: str) -> str:
    raw = str(sql or "").strip()
    if not raw:
        return ""
    try:
        tree = sqlglot.parse_one(raw, read="postgres")
        return " ".join(tree.sql(dialect="postgres").lower().split())
    except (sqlglot.errors.SqlglotError, ValueError):
        return " ".join(raw.rstrip(";").lower().split())


def _normalize_cell(val: Any) -> Any:
    if isinstance(val, Decimal):
        return round(float(val), 4)
    if isinstance(val, float):
        return round(val, 4)
    if hasattr(val, "isoformat"):
        return val.isoformat()
    return val


def results_match(
    pred_rows: list[tuple[Any, ...]] | list[list[Any]],
    gold_rows: list[tuple[Any, ...]] | list[list[Any]],
    *,
    ordered: bool = False,
) -> bool:
    """İki PostgreSQL sonuç kümesinin satır değerleri bazında eşleşip eşleşmediğini kontrol eder."""
    norm_pred = [tuple(_normalize_cell(c) for c in row) for row in pred_rows]
    norm_gold = [tuple(_normalize_cell(c) for c in row) for row in gold_rows]
    if len(norm_pred) != len(norm_gold):
        return False
    if ordered:
        return norm_pred == norm_gold
    return sorted(norm_pred, key=repr) == sorted(norm_gold, key=repr)


def compute_mode_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Tek bir modun koşum kayıtlarından EX, EM, p50/p95, repair ve netleştirme metriklerini hesaplar."""
    sql_records = [r for r in records if not r.get("expect_clarification")]
    clarify_records = [r for r in records if r.get("expect_clarification")]
    latencies = [float(r["latency_ms"]) for r in records if r.get("latency_ms") is not None]

    ex_hits = sum(1 for r in sql_records if r.get("ex_match"))
    em_hits = sum(1 for r in sql_records if r.get("em_match"))
    false_clarifies = sum(1 for r in sql_records if r.get("asked_clarification"))
    missed_clarifies = sum(1 for r in clarify_records if not r.get("asked_clarification"))

    repair_attempted = [r for r in sql_records if r.get("repair_attempted")]
    repair_recovered = sum(1 for r in repair_attempted if r.get("repair_recovered"))

    return {
        "total_runs": len(records),
        "sql_runs": len(sql_records),
        "clarify_runs": len(clarify_records),
        "EX": round(ex_hits / len(sql_records), 4) if sql_records else None,
        "EM": round(em_hits / len(sql_records), 4) if sql_records else None,
        "latency_p50_ms": _percentile(latencies, 50.0),
        "latency_p95_ms": _percentile(latencies, 95.0),
        "repair_attempts": len(repair_attempted),
        "repair_recovery_rate": (
            round(repair_recovered / len(repair_attempted), 4) if repair_attempted else None
        ),
        "false_clarify_rate": (
            round(false_clarifies / len(sql_records), 4) if sql_records else None
        ),
        "missed_clarify_rate": (
            round(missed_clarifies / len(clarify_records), 4) if clarify_records else None
        ),
    }


def check_ollama_health(base_url: str, timeout: float = 1.5) -> tuple[bool, str]:
    url = base_url.rstrip("/") + "/api/tags"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                return True, "ok"
            return False, f"HTTP {resp.status}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return False, str(exc)


def check_postgres_health() -> tuple[bool, str]:
    try:
        admin_dsn = get_admin_dsn()
        reader_dsn = get_reader_dsn()
    except ConfigurationError as exc:
        return False, f"DSN tanımlı değil: {exc}"
    try:
        with psycopg.connect(admin_dsn, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        with psycopg.connect(reader_dsn, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        return True, "ok"
    except (psycopg.Error, OSError) as exc:
        return False, str(exc)


def _seed_benchmark_schemas(benchmarks_dir: Path, admin_dsn: str) -> list[str]:
    seeded: list[str] = []
    with psycopg.connect(admin_dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            for suite_dir in sorted(p for p in benchmarks_dir.iterdir() if p.is_dir()):
                schema_sql = suite_dir / "schema.sql"
                seed_sql = suite_dir / "seed.sql"
                if schema_sql.exists():
                    cur.execute(schema_sql.read_text(encoding="utf-8"))
                if seed_sql.exists():
                    cur.execute(seed_sql.read_text(encoding="utf-8"))
                seeded.append(suite_dir.name)
    return seeded


def _execute_gold_sql(reader_dsn: str, sql: str) -> list[tuple[Any, ...]]:
    with psycopg.connect(reader_dsn, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute("SET statement_timeout = '5000'")
            cur.execute(sql)
            return list(cur.fetchall())


def _run_live_mode(
    *,
    mode: str,
    cases: list[dict[str, Any]],
    repeats: int,
    model: str,
    reader_dsn: str,
) -> dict[str, Any]:
    rag_mode = "E0" if mode == "E0" else "E1"
    graph_flag = "true" if mode == "E1+graph" else "false"
    prev_graph_env = os.environ.get("SQLDENE_GRAPH_RAG_ENABLED")
    os.environ["SQLDENE_GRAPH_RAG_ENABLED"] = graph_flag

    records: list[dict[str, Any]] = []
    try:
        for rep_idx in range(repeats):
            for case in cases:
                schema = str(case.get("schema", "lab"))
                question = str(case.get("question", ""))
                gold_sql = str(case.get("gold_sql", "")).strip()
                expect_clarify = bool(case.get("expect_clarification", False))
                ordered = bool(case.get("ordered", False))

                t0 = time.perf_counter()
                prep = orchestrator.sorgu_hazirla(
                    soru=question,
                    veri_seti=schema,
                    rag_modu=rag_mode,
                    model=model,
                    otomatik_onar=True,
                )
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

                durum = str(prep.get("durum", ""))
                asked_clarify = durum == "NETLESTIRME_GEREKIYOR"
                pred_sql = str(prep.get("uretilen_sql", "")).strip()
                ekstra = prep.get("ekstra") or {}
                repair_attempted = bool(ekstra.get("onarim_denendi", False))
                repair_recovered = bool(ekstra.get("onarim_basarili", False))

                em_match = False
                ex_match = False
                if not expect_clarify and pred_sql and gold_sql:
                    em_match = _canonical_ast_sql(pred_sql) == _canonical_ast_sql(gold_sql)
                    if durum == "ONAY_BEKLIYOR" and prep.get("onay_parmak_izi"):
                        exec_res = orchestrator.sorgu_yurut(
                            hazir_paket=prep,
                            onay_parmak_izi_degeri=str(prep["onay_parmak_izi"]),
                        )
                        yurutme = exec_res.get("yurutme_sonucu") or {}
                        if yurutme.get("ok"):
                            pred_rows = yurutme.get("rows") or []
                            gold_rows = _execute_gold_sql(reader_dsn, gold_sql)
                            ex_match = results_match(pred_rows, gold_rows, ordered=ordered)

                records.append({
                    "repeat": rep_idx + 1,
                    "case_id": case.get("id"),
                    "schema": schema,
                    "expect_clarification": expect_clarify,
                    "asked_clarification": asked_clarify,
                    "durum": durum,
                    "em_match": em_match,
                    "ex_match": ex_match,
                    "latency_ms": latency_ms,
                    "repair_attempted": repair_attempted,
                    "repair_recovered": repair_recovered,
                })
    finally:
        if prev_graph_env is None:
            os.environ.pop("SQLDENE_GRAPH_RAG_ENABLED", None)
        else:
            os.environ["SQLDENE_GRAPH_RAG_ENABLED"] = prev_graph_env

    return {
        "mode": mode,
        "status": "MEASURED",
        "metrics": compute_mode_metrics(records),
        "records": records,
    }


def _fmt_rate(val: float | None) -> str:
    if val is None:
        return "OLCULMEDI"
    return f"{val * 100:.1f}%"


def _fmt_ms(val: float | None) -> str:
    if val is None:
        return "OLCULMEDI"
    return f"{val:.1f} ms"


def render_markdown_summary(report: dict[str, Any]) -> str:
    """Rapor sözlüğünden dokümanlara gömülebilecek Markdown özet tablosu üretir."""
    lines = [
        f"**Son Değerlendirme Zamanı (UTC):** `{report['generated_at']}`  ",
        f"**Durum:** `{report['status']}`"
        + (f" — {report['reason']}" if report.get("reason") else "")
        + "  ",
        f"**Model:** `{report['model']}` | **Tekrar:** `{report['repeats']}` | "
        f"**Şemalar ({len(report['schemas'])}):** `{', '.join(report['schemas'])}` | "
        f"**Toplam Vaka:** `{report['total_cases']}` | "
        f"**Sızıntı Kapısı:** `{'GECTI (0 ihlal)' if report['leakage_passed'] else 'KALDI'}`",
        "",
        "| Mod | Durum | EX | EM | Latency p50 | Latency p95 | Repair Recovery | False-Clarify | Missed-Clarify |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for mode_name, payload in report["modes"].items():
        m = payload.get("metrics") or {}
        st = payload.get("status", "OLCULMEDI")
        if st != "MEASURED":
            lines.append(
                f"| `{mode_name}` | `{st}` | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI | OLCULMEDI |"
            )
        else:
            lines.append(
                f"| `{mode_name}` | `OLCULDU` | {_fmt_rate(m.get('EX'))} | {_fmt_rate(m.get('EM'))} | "
                f"{_fmt_ms(m.get('latency_p50_ms'))} | {_fmt_ms(m.get('latency_p95_ms'))} | "
                f"{_fmt_rate(m.get('repair_recovery_rate'))} | {_fmt_rate(m.get('false_clarify_rate'))} | "
                f"{_fmt_rate(m.get('missed_clarify_rate'))} |"
            )
    return "\n".join(lines)


def update_markdown_block(path: Path, rendered_block: str) -> bool:
    """Verilen Markdown dosyasındaki EVAL_RESULTS işaretçi bloğunu günceller."""
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(
        re.escape(MARKER_START) + r".*?" + re.escape(MARKER_END),
        flags=re.DOTALL,
    )
    replacement = f"{MARKER_START}\n{rendered_block}\n{MARKER_END}"
    if not pattern.search(text):
        return False
    updated = pattern.sub(replacement, text, count=1)
    path.write_text(updated, encoding="utf-8")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sızıntısız çok şemalı canlı eval ve rapor üreteci")
    parser.add_argument("--benchmarks-dir", type=Path, default=ROOT / "benchmarks")
    parser.add_argument("--few-shot-path", type=Path, default=ROOT / "data" / "few_shot.jsonl")
    parser.add_argument("--modes", nargs="+", default=["E0", "E1", "E1+graph"])
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--model", type=str, default=os.getenv("SQLDENE_MODEL", "qwen3.5:4b"))
    parser.add_argument("--ollama-url", type=str, default=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"))
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs" / "eval")
    parser.add_argument("--update-docs", action="store_true", help="README ve kabul raporundaki şablon bloklarını günceller")
    args = parser.parse_args(argv)

    cases = load_benchmark_cases(args.benchmarks_dir)
    few_shots = load_few_shots(args.few_shot_path)
    leak_report = check_leakage(cases, few_shots)
    if not leak_report["passed"]:
        print(
            f"HATA: Veri sızıntısı tespit edildi ({leak_report['total_violations']} ihlal). "
            "Önce `python scripts/check_benchmark_leakage.py` çıktısını temizleyin.",
            file=sys.stderr,
        )
        return 1

    schemas = sorted({str(c.get("schema", "")) for c in cases if c.get("schema")})
    ollama_ok, ollama_msg = check_ollama_health(args.ollama_url)
    pg_ok, pg_msg = check_postgres_health()

    missing_reasons: list[str] = []
    if not ollama_ok:
        missing_reasons.append(f"Ollama erişimi yok ({args.ollama_url}: {ollama_msg})")
    if not pg_ok:
        missing_reasons.append(f"PostgreSQL erişimi yok ({pg_msg})")

    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model": args.model,
        "repeats": max(1, int(args.repeats)),
        "schemas": schemas,
        "total_cases": len(cases),
        "leakage_passed": True,
        "status": "OLCULMEDI" if missing_reasons else "OLCULDU",
        "reason": "; ".join(missing_reasons),
        "modes": {},
    }

    if missing_reasons:
        print(f"çalıştırılamadı: {report['reason']}")
        for mode in args.modes:
            report["modes"][mode] = {"mode": mode, "status": "OLCULMEDI", "metrics": {}, "records": []}
    else:
        admin_dsn = get_admin_dsn()
        reader_dsn = get_reader_dsn()
        _seed_benchmark_schemas(args.benchmarks_dir, admin_dsn)
        for mode in args.modes:
            report["modes"][mode] = _run_live_mode(
                mode=mode,
                cases=cases,
                repeats=report["repeats"],
                model=args.model,
                reader_dsn=reader_dsn,
            )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.output_dir / "eval_report.json"
    md_path = args.output_dir / "eval_report.md"
    md_block = render_markdown_summary(report)

    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text("# Sızıntısız Çok Şemalı Eval Raporu\n\n" + md_block + "\n", encoding="utf-8")

    if args.update_docs:
        for doc_path in DEFAULT_DOC_TARGETS:
            updated = update_markdown_block(doc_path, md_block)
            print(f"Belge güncelleme ({doc_path.name}): {'GÜNCELLENDİ' if updated else 'İŞARETÇİ BULUNAMADI'}")

    print(f"JSON rapor: {json_path}")
    print(f"Markdown rapor: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
