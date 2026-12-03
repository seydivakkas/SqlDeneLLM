"""Türkçe Göreli Tarih Çözümleyici: 'geçen ay', 'son 3 ay', 'bu yıl' vb. ifadeleri ISO tarihlere çevirir."""

from __future__ import annotations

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


def resolve_temporal(question: str, ref_date: date | None = None) -> list[dict[str, Any]]:
    """Sorudaki Türkçe göreli tarih ifadelerini [start_date, end_date) aralıklarına çözümler."""
    today = ref_date or date.today()
    q_norm = knowledge.normalized(question)
    hints: list[dict[str, Any]] = []

    # Bugün / Dün
    if re.search(r"\bbugun\b", q_norm):
        nxt = today + timedelta(days=1)
        hints.append({
            "expression": "bugün",
            "start": today.isoformat(),
            "end": nxt.isoformat(),
            "sql_hint": f">= DATE '{today.isoformat()}' AND < DATE '{nxt.isoformat()}'",
        })
    if re.search(r"\bdun\b", q_norm):
        yest = today - timedelta(days=1)
        hints.append({
            "expression": "dün",
            "start": yest.isoformat(),
            "end": today.isoformat(),
            "sql_hint": f">= DATE '{yest.isoformat()}' AND < DATE '{today.isoformat()}'",
        })

    # Geçen ay / Bu ay
    this_month_start = _first_of_month(today)
    next_month_start = _add_months(this_month_start, 1)
    if re.search(r"\bgecen\s+ay\b", q_norm):
        prev_start = _add_months(this_month_start, -1)
        hints.append({
            "expression": "geçen ay",
            "start": prev_start.isoformat(),
            "end": this_month_start.isoformat(),
            "sql_hint": f">= DATE '{prev_start.isoformat()}' AND < DATE '{this_month_start.isoformat()}'",
        })
    if re.search(r"\bbu\s+ay\b", q_norm):
        hints.append({
            "expression": "bu ay",
            "start": this_month_start.isoformat(),
            "end": next_month_start.isoformat(),
            "sql_hint": f">= DATE '{this_month_start.isoformat()}' AND < DATE '{next_month_start.isoformat()}'",
        })

    # Son N ay
    m_months = re.search(r"\bson\s+(\d+)\s+ay\b", q_norm)
    if m_months:
        n = int(m_months.group(1))
        start_m = _add_months(this_month_start, -n)
        hints.append({
            "expression": f"son {n} ay",
            "start": start_m.isoformat(),
            "end": next_month_start.isoformat(),
            "sql_hint": f">= DATE '{start_m.isoformat()}' AND < DATE '{next_month_start.isoformat()}'",
        })

    # Son N gün
    m_days = re.search(r"\bson\s+(\d+)\s+gun\b", q_norm)
    if m_days:
        n = int(m_days.group(1))
        start_d = today - timedelta(days=n)
        nxt = today + timedelta(days=1)
        hints.append({
            "expression": f"son {n} gün",
            "start": start_d.isoformat(),
            "end": nxt.isoformat(),
            "sql_hint": f">= DATE '{start_d.isoformat()}' AND < DATE '{nxt.isoformat()}'",
        })

    # Bu yıl / Geçen yıl
    if re.search(r"\bbu\s+yil\b", q_norm):
        s = date(today.year, 1, 1)
        e = date(today.year + 1, 1, 1)
        hints.append({
            "expression": "bu yıl",
            "start": s.isoformat(),
            "end": e.isoformat(),
            "sql_hint": f">= DATE '{s.isoformat()}' AND < DATE '{e.isoformat()}'",
        })
    if re.search(r"\bgecen\s+yil\b", q_norm):
        s = date(today.year - 1, 1, 1)
        e = date(today.year, 1, 1)
        hints.append({
            "expression": "geçen yıl",
            "start": s.isoformat(),
            "end": e.isoformat(),
            "sql_hint": f">= DATE '{s.isoformat()}' AND < DATE '{e.isoformat()}'",
        })

    # Bu çeyrek / Geçen çeyrek
    q_idx = (today.month - 1) // 3
    q_start = date(today.year, q_idx * 3 + 1, 1)
    q_end = _add_months(q_start, 3)
    if re.search(r"\bbu\s+ceyrek\b", q_norm):
        hints.append({
            "expression": "bu çeyrek",
            "start": q_start.isoformat(),
            "end": q_end.isoformat(),
            "sql_hint": f">= DATE '{q_start.isoformat()}' AND < DATE '{q_end.isoformat()}'",
        })
    if re.search(r"\bgecen\s+ceyrek\b", q_norm):
        pq_start = _add_months(q_start, -3)
        hints.append({
            "expression": "geçen çeyrek",
            "start": pq_start.isoformat(),
            "end": q_start.isoformat(),
            "sql_hint": f">= DATE '{pq_start.isoformat()}' AND < DATE '{q_start.isoformat()}'",
        })

    return hints
