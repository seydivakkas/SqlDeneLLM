"""Sonuç Zekâsı (F08): Dinamik grafik seçimi (Plotly), Türkçe sayı biçimleme, veriye dayalı yorum ve PDF raporu."""

from __future__ import annotations

from decimal import Decimal
import io
import logging
import numbers
import re
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as _xml_escape

import pandas as pd

logger = logging.getLogger(__name__)


def format_tr_number(val: Any) -> str:
    """Sayıları Türkçe biçime (binlik nokta, ondalık virgül) çevirir."""
    if val is None or (isinstance(val, (float, numbers.Real)) and pd.isna(val)):
        return "—"
    if isinstance(val, bool):
        return "Evet" if val else "Hayır"
    if isinstance(val, numbers.Integral):
        return f"{int(val):,}".replace(",", ".")
    if isinstance(val, Decimal):
        val = float(val)
    if isinstance(val, numbers.Real):
        fval = float(val)
        if fval.is_integer():
            return f"{int(fval):,}".replace(",", ".")
        formatted = f"{fval:,.2f}"
        return formatted.replace(",", "X").replace(".", ",").replace("X", ".")
    return str(val)


def _coerce_numeric_series(s: pd.Series) -> pd.Series | None:
    """Native sayısal veya PostgreSQL Decimal/sayısal object sütunlarını float/numeric seriye çevirir."""
    if pd.api.types.is_bool_dtype(s):
        return None
    if pd.api.types.is_numeric_dtype(s):
        return pd.to_numeric(s, errors="coerce")
    non_null = s.dropna()
    if non_null.empty:
        return None
    if all(isinstance(v, (int, float, Decimal)) and not isinstance(v, bool) for v in non_null):
        return pd.to_numeric(s.map(lambda v: float(v) if isinstance(v, Decimal) else v), errors="coerce")
    converted = pd.to_numeric(non_null, errors="coerce")
    if converted.notna().all():
        return pd.to_numeric(s, errors="coerce")
    return None


def _numeric_and_category_cols(df: pd.DataFrame) -> tuple[list[str], list[str]]:
    num_cols = [c for c in df.columns if _coerce_numeric_series(df[c]) is not None]
    cat_cols = [c for c in df.columns if c not in num_cols]
    return num_cols, cat_cols


def recommend_chart(df: pd.DataFrame) -> str:
    """Tablo yapısına göre en uygun grafik türünü (kpi, line, bar, pie, scatter, table) önerir."""
    if df.empty:
        return "table"
    if len(df) == 1 and len(df.columns) <= 2:
        return "kpi"

    num_cols, cat_cols = _numeric_and_category_cols(df)
    if not num_cols:
        return "table"

    if cat_cols:
        first_cat = str(cat_cols[0]).lower()
        sample_str = " ".join(str(x) for x in df[cat_cols[0]].head(5).tolist())
        if any(k in first_cat for k in ("date", "tarih", "month", "ay", "yil", "year", "donem", "gun")) or re.search(r"\d{4}-\d{2}", sample_str):
            return "line"
        if 2 <= len(df) <= 6 and len(num_cols) == 1:
            num_series = _coerce_numeric_series(df[num_cols[0]])
            if num_series is not None and (num_series.dropna() >= 0).all():
                return "bar"
        return "bar"

    if len(num_cols) >= 2 and len(df) >= 3:
        return "scatter"
    return "table"


def build_plotly_figure(df: pd.DataFrame, chart_type: str = "auto", title: str = "") -> Any:
    """Veri çerçevesi ve seçilen grafik türü için etkileşimli Plotly grafiği üretir."""
    import plotly.express as px

    if df.empty:
        return None
    chosen = recommend_chart(df) if chart_type == "auto" else chart_type
    if chosen in {"kpi", "table"}:
        return None

    num_cols, cat_cols = _numeric_and_category_cols(df)
    if not num_cols:
        return None

    x_col = cat_cols[0] if cat_cols else df.columns[0]
    y_col = num_cols[0] if num_cols[0] != x_col else (num_cols[1] if len(num_cols) > 1 else num_cols[0])
    plot_df = df.head(30).copy()
    for nc in num_cols:
        coerced = _coerce_numeric_series(plot_df[nc])
        if coerced is not None:
            plot_df[nc] = coerced

    if chosen == "line":
        fig = px.line(plot_df, x=x_col, y=y_col, markers=True, title=title or None)
    elif chosen == "pie":
        fig = px.pie(plot_df, names=x_col, values=y_col, title=title or None)
    elif chosen == "scatter":
        sx = num_cols[0] if len(num_cols) >= 2 else x_col
        sy = num_cols[1] if len(num_cols) >= 2 else y_col
        fig = px.scatter(plot_df, x=sx, y=sy, title=title or None)
    else:
        fig = px.bar(plot_df, x=x_col, y=y_col, title=title or None, text_auto=".2s")

    fig.update_layout(
        margin=dict(l=20, r=20, t=40 if title else 16, b=20),
        height=360,
        template="plotly_white",
    )
    return fig


def _is_id_like_column(col_name: str) -> bool:
    low = str(col_name or "").strip().lower()
    return low == "id" or low.endswith(("_id", "_no", "_kod", "_kodu", "_key"))


def analyze_results(
    question: str,
    df: pd.DataFrame,
    sql: str = "",
    schema_name: str = "lab",
    truncated: bool = False,
    row_limit: int = 1000,
    source: str = "POSTGRESQL",
) -> dict[str, Any]:
    """Yalnızca gerçek sorgu sonuçlarından türetilen Türkçe özet, KPI ve makuliyet uyarıları üretir."""
    rec_chart = recommend_chart(df)
    warnings: list[str] = []
    summary_lines: list[str] = []
    kpis: list[dict[str, str]] = []
    is_demo = str(source or "").upper() in {"DEMO_FIXTURE_RO", "SQLITE_DEMO"}
    is_truncated = bool(truncated or len(df) >= max(1, int(row_limit)))

    if is_demo:
        warnings.append("Bu sonuç canlı PostgreSQL yerine salt okunur demo referans verisinden üretildi.")

    if df.empty:
        warnings.append("Sorgu geçerli çalıştı ancak eşleşen kayıt bulunamadı.")
        summary_lines.append(f"`{schema_name}` şemasında bu kritere uyan 0 kayıt döndü.")
        return {
            "recommended_chart": "table",
            "summary_lines": summary_lines,
            "warnings": warnings,
            "kpis": kpis,
            "data_grounded": True,
            "source": source,
            "truncated": False,
        }

    row_count = len(df)
    if is_truncated:
        warnings.append(f"Güvenlik sınırı nedeniyle en fazla {format_tr_number(row_limit)} satır getirildi; sonuç kırpılmış olabilir.")

    summary_lines.append(f"`{schema_name}` şemasından toplam **{format_tr_number(row_count)}** satır ve **{len(df.columns)}** sütun döndü.")

    num_cols, cat_cols = _numeric_and_category_cols(df)
    metric_cols = [c for c in num_cols if not _is_id_like_column(c)] or num_cols
    for nc in metric_cols[:2]:
        coerced = _coerce_numeric_series(df[nc])
        series = (coerced if coerced is not None else pd.to_numeric(df[nc], errors="coerce")).dropna()
        if series.empty:
            warnings.append(f"`{nc}` sütunundaki tüm değerler boş (NULL).")
            continue
        total_val = float(series.sum())
        avg_val = float(series.mean())
        min_val = float(series.min())
        max_val = float(series.max())
        if min_val < 0 and any(k in nc.lower() for k in ("ciro", "amount", "tutar", "adet", "quantity", "count", "salary", "maas")):
            warnings.append(f"`{nc}` sütununda negatif değer tespit edildi (en düşük: {format_tr_number(min_val)}).")

        if row_count == 1:
            kpis.append({"label": nc, "value": format_tr_number(series.iloc[0])})
            summary_lines.append(f"**{nc}** değeri **{format_tr_number(series.iloc[0])}** olarak hesaplandı.")
        else:
            kpis.append({"label": f"Toplam {nc}", "value": format_tr_number(total_val)})
            kpis.append({"label": f"Ortalama {nc}", "value": format_tr_number(avg_val)})
            summary_lines.append(
                f"**{nc}** için toplam **{format_tr_number(total_val)}**, ortalama **{format_tr_number(avg_val)}** "
                f"(en düşük: {format_tr_number(min_val)}, en yüksek: {format_tr_number(max_val)})."
            )

    if cat_cols and metric_cols and row_count > 1:
        c_col = cat_cols[0]
        n_col = metric_cols[0]
        valid_df = df[[c_col, n_col]].copy()
        valid_df[n_col] = pd.to_numeric(valid_df[n_col].map(lambda v: float(v) if isinstance(v, Decimal) else v), errors="coerce")
        valid_df = valid_df.dropna()
        if not valid_df.empty:
            ordered_df = valid_df.sort_values(n_col, ascending=False)
            top_row = ordered_df.iloc[0]
            bot_row = ordered_df.iloc[-1]
            top_val = float(top_row[n_col])
            bot_val = float(bot_row[n_col])
            total_val = float(valid_df[n_col].sum())
            share_txt = ""
            if total_val > 0 and (valid_df[n_col] >= 0).all():
                share_pct = (top_val / total_val) * 100.0
                share_txt = f" (toplamın **%{format_tr_number(share_pct)}**'i)"
            gap_txt = ""
            if len(ordered_df) >= 2:
                second_row = ordered_df.iloc[1]
                diff_val = top_val - float(second_row[n_col])
                gap_txt = f" İkinci sıradaki **{second_row[c_col]}** ile fark: **{format_tr_number(diff_val)}**."
            summary_lines.append(
                f"En yüksek **{n_col}** değerine sahip kayıt: **{top_row[c_col]}** "
                f"({format_tr_number(top_val)}){share_txt}; "
                f"en düşük: **{bot_row[c_col]}** ({format_tr_number(bot_val)}).{gap_txt}"
            )

    return {
        "recommended_chart": rec_chart,
        "summary_lines": summary_lines,
        "warnings": warnings,
        "kpis": kpis[:4],
        "data_grounded": True,
        "source": source,
        "truncated": is_truncated,
    }


def _register_tr_font() -> str:
    """ReportLab için Windows üzerindeki Türkçe destekli TrueType fontunu kaydeder."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    candidates = [
        ("TRFont", Path(r"C:\Windows\Fonts\arial.ttf")),
        ("TRFont", Path(r"C:\Windows\Fonts\segoeui.ttf")),
        ("TRFont", Path(r"C:\Windows\Fonts\calibri.ttf")),
        ("TRFont", Path(r"C:\Windows\Fonts\DejaVuSans.ttf")),
    ]
    for font_name, fpath in candidates:
        if fpath.exists():
            try:
                if font_name not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(font_name, str(fpath)))
                return font_name
            except (OSError, ValueError, RuntimeError) as exc:
                logger.warning("PDF font yüklenemedi (%s): %s", fpath, exc)
                continue
    return "Helvetica"


def export_pdf_report(
    question: str,
    df: pd.DataFrame,
    sql: str,
    analysis: dict[str, Any],
    schema_name: str = "lab",
) -> bytes:
    """Sorgu, Türkçe özet, SQL ve ilk 30 sonuç satırından PDF raporu üretir."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    font_name = _register_tr_font()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=28)

    h_style = ParagraphStyle("TRHeading", fontName=font_name, fontSize=14, leading=18, textColor=colors.HexColor("#12243d"))
    b_style = ParagraphStyle("TRBody", fontName=font_name, fontSize=9.5, leading=13, textColor=colors.HexColor("#192b42"))
    c_style = ParagraphStyle("TRCode", fontName=font_name, fontSize=8.5, leading=11, textColor=colors.HexColor("#243b55"))

    story: list[Any] = [
        Paragraph(_xml_escape(f"TRSQL Studio — Sonuç Raporu ({schema_name})"), h_style),
        Spacer(1, 8),
        Paragraph(f"<b>Soru:</b> {_xml_escape(str(question or '—'))}", b_style),
        Spacer(1, 6),
    ]

    for line in analysis.get("summary_lines", []):
        clean_line = _xml_escape(str(line).replace("**", "").replace("`", ""))
        story.append(Paragraph(f"• {clean_line}", b_style))
    for warn in analysis.get("warnings", []):
        story.append(Paragraph(f"Uyarı: {_xml_escape(str(warn))}", b_style))

    story.append(Spacer(1, 6))
    story.append(Paragraph(f"<b>SQL:</b> {_xml_escape(str(sql or '—'))}", c_style))
    story.append(Spacer(1, 10))

    if not df.empty:
        preview = df.head(30)
        headers = [str(c) for c in preview.columns]
        data = [headers]
        for row in preview.itertuples(index=False, name=None):
            data.append([
                format_tr_number(v) if isinstance(v, (int, float)) else str(v if v is not None else "—")[:45]
                for v in row
            ])
        tbl = Table(data, repeatRows=1)
        tbl.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), font_name),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#12243d")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(tbl)

    doc.build(story)
    return buf.getvalue()
