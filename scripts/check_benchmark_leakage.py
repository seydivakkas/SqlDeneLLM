"""AST-fingerprint ve soru benzerliği tabanlı benchmark veri sızıntısı kapısı (Faz 7).

`data/few_shot.jsonl` ile `benchmarks/*/gold_queries.json` arasında:
  - birebir / normalize edilmiş / yüksek benzerlikli (Jaccard >= 0.85) soru çakışması = 0
  - SQLGlot AST şablon parmak izi çakışması = 0
olmasını zorunlu kılar. Tek bir çakışma tespit edilirse exit code 1 döndürür.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import sqlglot
from sqlglot import exp

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqldene import bilgi_tabani as knowledge  # noqa: E402
from sqldene.sizinti_analizi import sql_sablon_parmak_izi  # noqa: E402


def strict_ast_template_fingerprint(sql: str) -> str:
    """Sabit değerleri, tablo/sütun niteleyicilerini ve SELECT alias'larını maskeleyerek AST şablonu üretir."""
    raw = str(sql or "").strip()
    if not raw:
        return ""
    try:
        tree = sqlglot.parse_one(raw, read="postgres")
    except (sqlglot.errors.SqlglotError, ValueError):
        return sql_sablon_parmak_izi(raw)

    cloned = tree.copy()
    for lit in cloned.find_all(exp.Literal):
        lit.set("this", "?")
        lit.set("is_string", False)
    for tbl in cloned.find_all(exp.Table):
        tbl.set("alias", None)
    for col in cloned.find_all(exp.Column):
        col.set("table", None)
    for alias in cloned.find_all(exp.Alias):
        alias.set("alias", None)
    canon = " ".join(cloned.sql(dialect="postgres").lower().split())
    return "AST_STRICT:" + hashlib.sha256(canon.encode("utf-8")).hexdigest()[:16]


def _question_tokens(text: str) -> set[str]:
    norm = knowledge.normalized(text)
    return {tok for tok in re.findall(r"[a-z0-9]+", norm) if len(tok) > 1}


def _jaccard_similarity(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def load_few_shots(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped:
            rows.append(json.loads(stripped))
    return rows


def load_benchmark_cases(benchmarks_dir: Path) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for gold_file in sorted(benchmarks_dir.glob("*/gold_queries.json")):
        suite_name = gold_file.parent.name
        payload = json.loads(gold_file.read_text(encoding="utf-8"))
        for item in payload:
            row = dict(item)
            row.setdefault("_suite", suite_name)
            cases.append(row)
    return cases


def check_leakage(
    benchmark_cases: list[dict[str, Any]],
    few_shots: list[dict[str, Any]],
    *,
    similarity_threshold: float = 0.85,
) -> dict[str, Any]:
    """Benchmark vakaları ile few-shot havuzu arasındaki soru ve AST çakışmalarını raporlar."""
    fs_entries: list[dict[str, Any]] = []
    for fs in few_shots:
        fs_id = str(fs.get("id", ""))
        fs_q = str(fs.get("question", ""))
        fs_sql = str(fs.get("sql", ""))
        fs_entries.append({
            "id": fs_id,
            "q_raw": " ".join(fs_q.strip().lower().split()),
            "q_norm": knowledge.normalized(fs_q),
            "q_tokens": _question_tokens(fs_q),
            "ast_fp": sql_sablon_parmak_izi(fs_sql),
            "strict_fp": strict_ast_template_fingerprint(fs_sql),
        })

    exact_question_hits: list[dict[str, Any]] = []
    similar_question_hits: list[dict[str, Any]] = []
    ast_template_hits: list[dict[str, Any]] = []

    for case in benchmark_cases:
        cid = str(case.get("id", ""))
        suite = str(case.get("_suite", case.get("schema", "")))
        q = str(case.get("question", ""))
        sql = str(case.get("gold_sql", case.get("sql", ""))).strip()

        q_raw = " ".join(q.strip().lower().split())
        q_norm = knowledge.normalized(q)
        q_tokens = _question_tokens(q)
        ast_fp = sql_sablon_parmak_izi(sql) if sql else ""
        strict_fp = strict_ast_template_fingerprint(sql) if sql else ""

        for fs in fs_entries:
            if q_raw and (q_raw == fs["q_raw"] or q_norm == fs["q_norm"]):
                exact_question_hits.append({
                    "case_id": cid,
                    "suite": suite,
                    "few_shot_id": fs["id"],
                    "question": q,
                })
                break
            sim = _jaccard_similarity(q_tokens, fs["q_tokens"])
            if sim >= similarity_threshold:
                similar_question_hits.append({
                    "case_id": cid,
                    "suite": suite,
                    "few_shot_id": fs["id"],
                    "similarity": round(sim, 4),
                    "question": q,
                })
                break

        if sql:
            for fs in fs_entries:
                if (ast_fp and ast_fp == fs["ast_fp"]) or (strict_fp and strict_fp == fs["strict_fp"]):
                    ast_template_hits.append({
                        "case_id": cid,
                        "suite": suite,
                        "few_shot_id": fs["id"],
                        "ast_fp": ast_fp,
                        "strict_fp": strict_fp,
                    })
                    break

    total_violations = len(exact_question_hits) + len(similar_question_hits) + len(ast_template_hits)
    return {
        "total_benchmark_cases": len(benchmark_cases),
        "total_few_shots": len(few_shots),
        "similarity_threshold": similarity_threshold,
        "exact_question_overlaps": exact_question_hits,
        "high_similarity_question_overlaps": similar_question_hits,
        "ast_template_overlaps": ast_template_hits,
        "total_violations": total_violations,
        "passed": total_violations == 0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark / Few-Shot veri sızıntısı CI kapısı")
    parser.add_argument(
        "--benchmarks-dir",
        type=Path,
        default=ROOT / "benchmarks",
        help="Çok şemalı benchmark klasörü (varsayılan: benchmarks/)",
    )
    parser.add_argument(
        "--few-shot-path",
        type=Path,
        default=ROOT / "data" / "few_shot.jsonl",
        help="Few-shot JSONL dosya yolu",
    )
    parser.add_argument(
        "--similarity-threshold",
        type=float,
        default=0.85,
        help="Yüksek soru benzerliği Jaccard eşiği (varsayılan: 0.85)",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Opsiyonel JSON rapor çıktı yolu",
    )
    args = parser.parse_args(argv)

    few_shots = load_few_shots(args.few_shot_path)
    cases = load_benchmark_cases(args.benchmarks_dir)
    if not cases:
        print(f"HATA: {args.benchmarks_dir} altında hiç gold_queries.json bulunamadı.", file=sys.stderr)
        return 1

    report = check_leakage(cases, few_shots, similarity_threshold=args.similarity_threshold)
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f"Benchmark Sızıntı Denetimi: {report['total_benchmark_cases']} vaka vs "
        f"{report['total_few_shots']} few-shot | "
        f"Birebir soru: {len(report['exact_question_overlaps'])} | "
        f"Yüksek benzerlik (>={args.similarity_threshold}): {len(report['high_similarity_question_overlaps'])} | "
        f"AST şablon çakışması: {len(report['ast_template_overlaps'])}"
    )

    if not report["passed"]:
        for label, key in [
            ("Birebir soru çakışması", "exact_question_overlaps"),
            ("Yüksek benzerlikli soru", "high_similarity_question_overlaps"),
            ("AST şablon çakışması", "ast_template_overlaps"),
        ]:
            for hit in report[key]:
                print(f"  [IHLAL] {label}: {hit}", file=sys.stderr)
        return 1

    print("SONUÇ: GEÇTİ (0 soru çakışması, 0 AST şablon çakışması)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
