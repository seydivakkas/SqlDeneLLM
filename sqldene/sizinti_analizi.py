"""Benchmark ve Few-Shot Havuzu Veri Sızıntısı Analizörü (FAZ 07 — F07.02)."""

from __future__ import annotations

import hashlib
import re
from typing import Any

import sqlglot
from sqlglot import exp

from sqldene import bilgi_tabani as knowledge


def sql_sablon_parmak_izi(sql: str) -> str:
    """SQLGlot AST üzerinde sabit değerleri ve tablo alias'larını maskeleyerek şablon parmak izi üretir."""
    raw = str(sql or "").strip()
    if not raw:
        return ""
    try:
        tree = sqlglot.parse_one(raw, read="postgres")
    except (sqlglot.errors.SqlglotError, ValueError):
        norm = re.sub(r"'[^']*'", "'?'", raw)
        norm = re.sub(r"\b\d+(?:\.\d+)?\b", "?", norm)
        return "RAW:" + hashlib.sha256(" ".join(norm.lower().split()).encode("utf-8")).hexdigest()[:12]

    cloned = tree.copy()
    for lit in cloned.find_all(exp.Literal):
        lit.set("this", "?")
        lit.set("is_string", False)
    for tbl in cloned.find_all(exp.Table):
        tbl.set("alias", None)
    for col in cloned.find_all(exp.Column):
        col.set("table", None)
    canon = " ".join(cloned.sql(dialect="postgres").lower().split())
    return "AST:" + hashlib.sha256(canon.encode("utf-8")).hexdigest()[:16]


def _sql_exact_norm(sql: str) -> str:
    try:
        return " ".join(sqlglot.parse_one(str(sql or ""), read="postgres").sql(dialect="postgres").lower().split())
    except (sqlglot.errors.SqlglotError, ValueError):
        return " ".join(str(sql or "").lower().split())


def benchmark_sizinti_raporu(
    benchmark_cases: list[dict[str, Any]],
    few_shots: list[dict[str, Any]],
) -> dict[str, Any]:
    """Benchmark soruları ile Few-Shot havuzu arasındaki birebir ve AST şablon sızıntısını ölçer."""
    fs_norm_qs = {knowledge.normalized(fs.get("question", "")): fs.get("id") for fs in few_shots}
    fs_raw_qs = {str(fs.get("question", "")).strip().lower(): fs.get("id") for fs in few_shots}
    fs_sqls = {_sql_exact_norm(fs.get("sql", "")): fs.get("id") for fs in few_shots}
    fs_fps = {sql_sablon_parmak_izi(fs.get("sql", "")): fs.get("id") for fs in few_shots}

    birebir_soru: list[str] = []
    normalize_soru: list[str] = []
    birebir_sql: list[str] = []
    sablon_ortusmesi: list[str] = []
    temiz_sorular: list[str] = []

    for case in benchmark_cases:
        cid = str(case.get("id", ""))
        q = str(case.get("question", ""))
        sql = str(case.get("gold_sql", case.get("sql", "")))

        q_raw = q.strip().lower()
        q_norm = knowledge.normalized(q)
        s_norm = _sql_exact_norm(sql)
        s_fp = sql_sablon_parmak_izi(sql)

        leaked = False
        if q_raw in fs_raw_qs:
            birebir_soru.append(cid)
            leaked = True
        if q_norm in fs_norm_qs:
            normalize_soru.append(cid)
            leaked = True
        if s_norm and s_norm in fs_sqls:
            birebir_sql.append(cid)
            leaked = True
        if s_fp and s_fp in fs_fps:
            sablon_ortusmesi.append(cid)
            leaked = True
        if not leaked:
            temiz_sorular.append(cid)

    return {
        "toplam_benchmark": len(benchmark_cases),
        "toplam_few_shot": len(few_shots),
        "birebir_soru": birebir_soru,
        "normalize_soru": normalize_soru,
        "birebir_sql": birebir_sql,
        "sablon_ortusmesi": sablon_ortusmesi,
        "temiz_sorular": temiz_sorular,
    }
