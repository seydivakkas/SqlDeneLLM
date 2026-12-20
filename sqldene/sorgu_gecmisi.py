"""Kalıcı Sorgu Geçmişi Yöneticisi (05): Maskelenmiş, atomik ve güvenli JSONL kayıt deposu."""

from __future__ import annotations

import json
import os
import re
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
GECMIS_DOSYASI = ROOT_DIR / "outputs" / "sorgu_gecmisi.jsonl"
_YAZMA_KILIDI = threading.Lock()


def mask_sensitive_text(text: str) -> str:
    """Parola, DSN, TCKN, telefon, e-posta, IBAN ve kart numarası gibi hassas verileri maskeler."""
    if not text:
        return ""
    s = str(text)
    # PostgreSQL / URI bağlantı adresleri
    s = re.sub(
        r"postgres(?:ql)?://[^\s'\"`]+",
        "postgresql://***:***@***",
        s,
        flags=re.IGNORECASE,
    )
    # Anahtar=değer biçimindeki parola/token/secret ifadeleri
    s = re.sub(
        r"(?i)\b(password|passwd|parola|sifre|secret|token|api_key)\b\s*[:=]\s*['\"]?[^\s'\",;)]+['\"]?",
        r"\1=***",
        s,
    )
    # E-posta adresleri
    s = re.sub(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "***@***.***", s)
    # IBAN (TR...)
    s = re.sub(r"\bTR\d{2}[\s0-9]{16,24}\b", "TR**********************", s, flags=re.IGNORECASE)
    # 16 haneli kart numaraları
    s = re.sub(r"\b(?:\d{4}[-\s]?){3}\d{4}\b", "****-****-****-****", s)
    # 11 haneli TCKN
    s = re.sub(r"\b[1-9]\d{10}\b", "***********", s)
    # Türkiye telefon numaraları (+90 / 05xx)
    s = re.sub(r"(?:\+90|0)\s*5\d{2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b", "05**-***-**-**", s)
    return s


def has_masked_placeholders(text: str) -> bool:
    """Metinde maskelenmiş yer tutucu bulunup bulunmadığını kontrol eder."""
    if not text:
        return False
    markers = ("***", "****-****-****-****", "***********", "05**-***-**-**", "TR**********************")
    return any(m in text for m in markers)


def _atomic_rewrite(records: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    content = "\n".join(json.dumps(r, ensure_ascii=False) for r in records)
    if content:
        content += "\n"
    tmp_path.write_text(content, encoding="utf-8")
    os.replace(tmp_path, path)


def append_record(
    question: str,
    dataset: str,
    schema: str,
    model: str,
    status: str,
    sql: str = "",
    tables: list[str] | None = None,
    rag_used: bool = True,
    memo_used: bool = False,
    duration_ms: int = 0,
    row_count: int | None = None,
    repair_count: int = 0,
    approval_status: str = "bekliyor",
    error_category: str = "",
    path: Path | None = None,
    sorgu_id: str | None = None,
    resolved_question: str = "",
    connection_id: str = "",
    schema_version: str = "",
    edited_sql: str = "",
    demo_reference: bool = False,
) -> dict[str, Any]:
    """Yeni bir sorgu geçmişi kaydını hassas verilerden arındırarak JSONL dosyasına ekler."""
    from sqldene import durum_makinesi as dm

    target = path or GECMIS_DOSYASI
    qid = sorgu_id or f"QID-{uuid.uuid4().hex[:10]}"
    tr_durum = dm.turkce_duruma_cevir(status)
    record = {
        "id": qid,
        "sorgu_id": qid,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "question": mask_sensitive_text(" ".join(str(question or "").split())),
        "resolved_question": mask_sensitive_text(" ".join(str(resolved_question or question or "").split())),
        "dataset": str(dataset or schema or "lab"),
        "schema": str(schema or "lab"),
        "connection_id": mask_sensitive_text(str(connection_id or "")),
        "schema_version": str(schema_version or ""),
        "model": str(model or "qwen3.5:4b"),
        "rag_used": bool(rag_used),
        "memo_used": bool(memo_used),
        "tables": list(dict.fromkeys(tables or [])),
        "sql": mask_sensitive_text(str(sql or "").strip()),
        "edited_sql": mask_sensitive_text(str(edited_sql or "").strip()),
        "duration_ms": max(0, int(duration_ms)),
        "row_count": row_count,
        "repair_count": max(0, int(repair_count)),
        "approval_status": str(approval_status),
        "status": str(status or tr_durum.value),
        "turkce_durum": tr_durum.value,
        "durum_aciklamasi": dm.durum_aciklamasi(tr_durum),
        "demo_reference": bool(demo_reference),
        "error_category": str(error_category or ""),
    }
    with _YAZMA_KILIDI:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def load_records(
    schema_filter: str = "ALL",
    status_filter: str = "ALL",
    search: str = "",
    limit: int = 200,
    path: Path | None = None,
) -> list[dict[str, Any]]:
    """Kayıtlı sorgu geçmişini en yeniden eskiye doğru filtreleyerek okur."""
    target = path or GECMIS_DOSYASI
    if not target.exists():
        return []
    items: list[dict[str, Any]] = []
    with _YAZMA_KILIDI:
        for line in target.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                items.append(rec)
            except (json.JSONDecodeError, ValueError, TypeError):
                continue

    items.reverse()
    s_low = (search or "").strip().lower()
    out: list[dict[str, Any]] = []
    from sqldene import durum_makinesi as dm

    for rec in items:
        if "sorgu_id" not in rec:
            rec["sorgu_id"] = rec.get("id", "")
        if "turkce_durum" not in rec:
            tr_d = dm.turkce_duruma_cevir(rec.get("status"))
            rec["turkce_durum"] = tr_d.value
            rec["durum_aciklamasi"] = dm.durum_aciklamasi(tr_d)
        if schema_filter != "ALL" and rec.get("schema") != schema_filter:
            continue
        if status_filter != "ALL" and rec.get("status") != status_filter and rec.get("turkce_durum") != status_filter:
            continue
        if s_low:
            hay = f"{rec.get('question', '')} {rec.get('sql', '')} {rec.get('schema', '')}".lower()
            if s_low not in hay:
                continue
        out.append(rec)
        if len(out) >= limit:
            break
    return out


def delete_record(record_id: str, path: Path | None = None) -> bool:
    """Belirtilen kimliğe sahip tek bir geçmiş kaydını siler."""
    target = path or GECMIS_DOSYASI
    if not target.exists():
        return False
    with _YAZMA_KILIDI:
        records = []
        removed = False
        for line in target.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except (json.JSONDecodeError, ValueError, TypeError):
                continue
            if rec.get("id") == record_id:
                removed = True
                continue
            records.append(rec)
        if removed:
            _atomic_rewrite(records, target)
        return removed


def clear_all_records(path: Path | None = None) -> int:
    """Tüm kalıcı sorgu geçmişi kayıtlarını temizler."""
    target = path or GECMIS_DOSYASI
    if not target.exists():
        return 0
    with _YAZMA_KILIDI:
        count = sum(1 for ln in target.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip())
        _atomic_rewrite([], target)
        return count
