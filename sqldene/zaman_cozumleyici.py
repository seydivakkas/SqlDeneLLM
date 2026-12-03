"""Türkçe Göreli Tarih Çözümleyici: 'geçen ay', 'son 3 ay', 'bu yıl' vb. ifadeleri ISO tarihlere çevirir."""

from __future__ import annotations

import os
import re
from datetime import date, timedelta
from typing import Any

from sqldene import bilgi_tabani as knowledge


def _first_of_month(d: date) -> date:
    return date(d.year, d.month, 1)


def _add_months(d: date, delta: int) -> date:
    total = (d.year * 12 + (d.month - 1)) + delta
    ny, nm = divmod(total, 12)
    return date(ny, nm + 1, 1)


def reference_date() -> date:
    """Göreli tarihlerin referans günü.

    `SQLDENE_REF_DATE=YYYY-MM-DD` tanımlıysa o gün kullanılır. Sabit demo verisiyle (2026-04..11)
    çalışan PoC'de "geçen ay" gibi ifadelerin takvim ilerledikçe boş sonuca düşmemesi ve
    benchmark'ın tekrarlanabilir olması için gereklidir. Tanımlı değilse bugünün tarihi.
    """
    raw = (os.getenv("SQLDENE_REF_DATE") or os.getenv("SQLDENE_REFERENCE_DATE") or "").strip()
    if raw:
        try:
            return date.fromisoformat(raw)
        except ValueError:
            pass
    return date.today()


def resolve_temporal(question: str, ref_date: date | None = None) -> list[dict[str, Any]]:
    """Sorudaki Türkçe göreli tarih ifadelerini [start_date, end_date) aralıklarına çözümler."""
    today = ref_date or reference_date()
    q_norm = knowledge.normalized(question)
    hints: list[dict[str, Any]] = []

    # Bugün / Dün (takvim)
    if re.search(r"\bbugun\b", q_norm):
        nxt = today + timedelta(days=1)
        hints.append({
            "expression": "bugün",
            "period_kind": "takvim",
            "start": today.isoformat(),
            "end": nxt.isoformat(),
            "sql_hint": f">= DATE '{today.isoformat()}' AND < DATE '{nxt.isoformat()}'",
        })
    if re.search(r"\bdun\b", q_norm):
        yest = today - timedelta(days=1)
        hints.append({
            "expression": "dün",
            "period_kind": "takvim",
            "start": yest.isoformat(),
            "end": today.isoformat(),
            "sql_hint": f">= DATE '{yest.isoformat()}' AND < DATE '{today.isoformat()}'",
        })

    # Bu hafta / Geçen hafta (Pazartesi başlangıçlı takvim haftası)
    this_week_start = today - timedelta(days=today.weekday())
    next_week_start = this_week_start + timedelta(days=7)
    if re.search(r"\bbu\s+hafta\b", q_norm):
        hints.append({
            "expression": "bu hafta",
            "period_kind": "takvim",
            "start": this_week_start.isoformat(),
            "end": next_week_start.isoformat(),
            "sql_hint": f">= DATE '{this_week_start.isoformat()}' AND < DATE '{next_week_start.isoformat()}'",
        })
    if re.search(r"\bgecen\s+hafta\b", q_norm):
        prev_week_start = this_week_start - timedelta(days=7)
        hints.append({
            "expression": "geçen hafta",
            "period_kind": "takvim",
            "start": prev_week_start.isoformat(),
            "end": this_week_start.isoformat(),
            "sql_hint": f">= DATE '{prev_week_start.isoformat()}' AND < DATE '{this_week_start.isoformat()}'",
        })

    # Geçen ay / Bu ay (takvim)
    this_month_start = _first_of_month(today)
    next_month_start = _add_months(this_month_start, 1)
    if re.search(r"\bgecen\s+ay\b", q_norm):
        prev_start = _add_months(this_month_start, -1)
        hints.append({
            "expression": "geçen ay",
            "period_kind": "takvim",
            "start": prev_start.isoformat(),
            "end": this_month_start.isoformat(),
            "sql_hint": f">= DATE '{prev_start.isoformat()}' AND < DATE '{this_month_start.isoformat()}'",
        })
    if re.search(r"\bbu\s+ay\b", q_norm):
        hints.append({
            "expression": "bu ay",
            "period_kind": "takvim",
            "start": this_month_start.isoformat(),
            "end": next_month_start.isoformat(),
            "sql_hint": f">= DATE '{this_month_start.isoformat()}' AND < DATE '{next_month_start.isoformat()}'",
        })

    # Son N ay (kayan pencere)
    for m_months in re.finditer(r"\bson\s+(\d+)\s+ay\b", q_norm):
        n = int(m_months.group(1))
        start_m = _add_months(this_month_start, -n)
        hints.append({
            "expression": f"son {n} ay",
            "period_kind": "kayan_pencere",
            "start": start_m.isoformat(),
            "end": next_month_start.isoformat(),
            "sql_hint": f">= DATE '{start_m.isoformat()}' AND < DATE '{next_month_start.isoformat()}'",
        })

    # Son N gün (kayan pencere)
    for m_days in re.finditer(r"\bson\s+(\d+)\s+gun\b", q_norm):
        n = max(1, int(m_days.group(1)))
        start_d = today - timedelta(days=n - 1)
        nxt = today + timedelta(days=1)
        hints.append({
            "expression": f"son {n} gün",
            "period_kind": "kayan_pencere",
            "start": start_d.isoformat(),
            "end": nxt.isoformat(),
            "sql_hint": f">= DATE '{start_d.isoformat()}' AND < DATE '{nxt.isoformat()}'",
        })

    # Bu yıl / Geçen yıl (takvim)
    if re.search(r"\bbu\s+yil\b", q_norm):
        s = date(today.year, 1, 1)
        e = date(today.year + 1, 1, 1)
        hints.append({
            "expression": "bu yıl",
            "period_kind": "takvim",
            "start": s.isoformat(),
            "end": e.isoformat(),
            "sql_hint": f">= DATE '{s.isoformat()}' AND < DATE '{e.isoformat()}'",
        })
    if re.search(r"\bgecen\s+yil\b", q_norm):
        s = date(today.year - 1, 1, 1)
        e = date(today.year, 1, 1)
        hints.append({
            "expression": "geçen yıl",
            "period_kind": "takvim",
            "start": s.isoformat(),
            "end": e.isoformat(),
            "sql_hint": f">= DATE '{s.isoformat()}' AND < DATE '{e.isoformat()}'",
        })

    # Bu çeyrek / Geçen çeyrek (takvim)
    q_idx = (today.month - 1) // 3
    q_start = date(today.year, q_idx * 3 + 1, 1)
    q_end = _add_months(q_start, 3)
    if re.search(r"\bbu\s+ceyrek\b", q_norm):
        hints.append({
            "expression": "bu çeyrek",
            "period_kind": "takvim",
            "start": q_start.isoformat(),
            "end": q_end.isoformat(),
            "sql_hint": f">= DATE '{q_start.isoformat()}' AND < DATE '{q_end.isoformat()}'",
        })
    if re.search(r"\bgecen\s+ceyrek\b", q_norm):
        pq_start = _add_months(q_start, -3)
        hints.append({
            "expression": "geçen çeyrek",
            "period_kind": "takvim",
            "start": pq_start.isoformat(),
            "end": q_start.isoformat(),
            "sql_hint": f">= DATE '{pq_start.isoformat()}' AND < DATE '{q_start.isoformat()}'",
        })

    return hints
