"""Geri Bildirim Döngüsü: Doğru/yanlış SQL değerlendirmelerini kaydeder ve few-shot havuzunu besler."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from sqldene import bilgi_tabani as knowledge, profiller as profiles

FEEDBACK_FILE = knowledge.ROOT_DIR / "outputs" / "feedback.jsonl"


def record_feedback(
    question: str,
    sql: str,
    schema_name: str,
    mode: str,
    model: str,
    is_correct: bool,
    note: str = "",
    promote_to_few_shot: bool = False,
    tables: list[str] | None = None,
    feedback_path: Path | None = None,
) -> dict[str, Any]:
    """Kullanıcı geri bildirimini outputs/feedback.jsonl dosyasına yazar ve istenirse few-shot havuzuna ekler."""
    target = feedback_path or FEEDBACK_FILE
    target.parent.mkdir(parents=True, exist_ok=True)

    entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "schema": schema_name,
        "mode": mode,
        "model": model,
        "question": " ".join(question.split()).strip(),
        "sql": sql.strip(),
        "verdict": "CORRECT" if is_correct else "INCORRECT",
        "note": note.strip(),
    }
    with target.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    promoted = None
    if is_correct and promote_to_few_shot:
        # Git'te izlenen benchmark/few_shot.jsonl havuzunu bozmadan izole profilde ONERILDI olarak sakla
        promoted = profiles.propose_profile_few_shot(
            schema_name or "lab",
            question,
            sql,
            tables=tables,
            tags=["feedback_verified", mode.lower()],
        )

    return {"recorded": True, "entry": entry, "promoted": promoted}


def list_feedback(limit: int = 50, feedback_path: Path | None = None) -> list[dict[str, Any]]:
    """Kaydedilmiş geri bildirimleri en yeniden eskiye doğru döndürür."""
    target = feedback_path or FEEDBACK_FILE
    if not target.exists():
        return []
    items = [
        json.loads(line)
        for line in target.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return list(reversed(items))[:limit]


def feedback_stats(feedback_path: Path | None = None) -> dict[str, int]:
    """Toplam, doğru ve hatalı geri bildirim sayılarını hesaplar."""
    items = list_feedback(limit=10000, feedback_path=feedback_path)
    correct = sum(1 for x in items if x.get("verdict") == "CORRECT")
    incorrect = sum(1 for x in items if x.get("verdict") == "INCORRECT")
    return {"total": len(items), "correct": correct, "incorrect": incorrect}
