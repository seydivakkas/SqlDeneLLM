"""Benchmark rapor üreticisi: summary.md, summary.json ve accuracy.svg."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _svg_accuracy(modes: dict[str, dict[str, Any]]) -> str:
    width, height = 560, 240
    left, bottom, top, right = 60, 40, 25, 25
    pw = width - left - right
    ph = height - top - bottom
    items = list(modes.items())
    bar_w = min(80, int(pw / max(1, len(items)) * 0.5))

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<line x1="{left}" y1="{height - bottom}" x2="{width - right}" y2="{height - bottom}" stroke="#cbd8e6"/>',
    ]
    for i, (mode, info) in enumerate(items):
        acc = float(info.get("accuracy", 0.0))
        cx = left + (i + 0.5) * pw / max(1, len(items))
        bh = ph * acc
        y = top + ph - bh
        parts.append(f'<rect x="{cx - bar_w / 2:.1f}" y="{y:.1f}" width="{bar_w}" height="{bh:.1f}" rx="5" fill="#205bb0"/>')
        parts.append(f'<text x="{cx:.1f}" y="{max(16, y - 6):.1f}" font-size="12" font-family="sans-serif" text-anchor="middle" fill="#192b42">{acc * 100:.1f}%</text>')
        parts.append(f'<text x="{cx:.1f}" y="{height - bottom + 18}" font-size="12" font-family="sans-serif" text-anchor="middle" fill="#49647f">{mode}</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def write_reports(report_data: dict[str, Any], out_dir: str | Path) -> dict[str, Path]:
    """summary.json, summary.md ve accuracy.svg dosyalarını üretir."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    json_path = out / "summary.json"
    md_path = out / "summary.md"
    svg_path = out / "accuracy.svg"

    json_path.write_text(json.dumps(report_data, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# SqlDeneLLM Benchmark Özeti",
        "",
        f"- Toplam senaryo: {report_data.get('total_cases', 0)}",
        f"- Veri dağılımı: {report_data.get('distributions', 1)}",
        "",
        "| Mod | Geçen | Toplam | Başarı (%) | Temiz (%) | Not |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for mode, info in report_data.get("modes", {}).items():
        clean_acc = info.get("clean_accuracy")
        clean_str = f"{clean_acc * 100:.1f}%" if clean_acc is not None else "—"
        note = "E2_MODUNDAN_E1_MODUNA_GECILDI (memo_fallback)" if info.get("memo_fallback") else "—"
        lines.append(
            f"| {mode} | {info.get('passed', 0)} | {info.get('total', 0)} | "
            f"{info.get('accuracy', 0.0) * 100:.1f}% | {clean_str} | {note} |"
        )
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    svg_path.write_text(_svg_accuracy(report_data.get("modes", {})), encoding="utf-8")

    return {"json": json_path, "md": md_path, "svg": svg_path}
