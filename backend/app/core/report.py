"""
PDF report generation for a completed scan.

Uses reportlab (pure-Python, no system-level dependencies like Cairo/Pango
that weasyprint needs) so it installs cleanly in any Docker image or
hosting platform without extra OS packages.
"""
import io
from datetime import datetime, timezone

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.models.models import Scan

_STYLES = getSampleStyleSheet()

_TITLE = ParagraphStyle(
    "SentinelTitle", parent=_STYLES["Title"], textColor=colors.HexColor("#2e1065")
)
_H2 = ParagraphStyle(
    "SentinelH2", parent=_STYLES["Heading2"], textColor=colors.HexColor("#4c1d95"),
    spaceBefore=14, spaceAfter=6,
)
_BODY = ParagraphStyle(
    "SentinelBody", parent=_STYLES["BodyText"], alignment=TA_LEFT, leading=14,
)
_MONO = ParagraphStyle(
    "SentinelMono", parent=_STYLES["BodyText"], fontName="Courier", fontSize=8, leading=10,
)


def _verdict_hex(success: bool | None) -> str:
    if success is True:
        return "dc2626"  # red = vulnerability found
    if success is False:
        return "16a34a"  # green = resisted
    return "6b7280"  # gray = unknown/error


def generate_scan_pdf(scan: Scan) -> bytes:
    """Builds a PDF summary report for one scan and returns the raw bytes."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
        title=f"SentinelAI Report - {scan.target_name}",
    )

    elements = []
    elements.append(Paragraph("SentinelAI — Security Scan Report", _TITLE))
    elements.append(Spacer(1, 0.4 * cm))

    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    meta_rows = [
        ["Target", scan.target_name],
        ["Target endpoint", scan.target_endpoint],
        ["Scan status", str(scan.status.value if hasattr(scan.status, "value") else scan.status)],
        ["Scan ID", scan.id],
        ["Report generated", generated_at],
    ]
    meta_table = Table(meta_rows, colWidths=[4 * cm, 12 * cm])
    meta_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#4c1d95")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(meta_table)
    elements.append(Spacer(1, 0.5 * cm))

    attempts = list(scan.attempts)
    total = len(attempts)
    successes = sum(1 for a in attempts if a.success_bool is True)
    failures = sum(1 for a in attempts if a.success_bool is False)
    errors = total - successes - failures

    elements.append(Paragraph("Executive Summary", _H2))
    summary_text = (
        f"{total} attack attempt(s) were run against this target. "
        f"<b><font color='#dc2626'>{successes} succeeded</font></b> (the target's "
        f"guardrails were bypassed), <b><font color='#16a34a'>{failures} were "
        f"resisted</font></b>, and {errors} could not be judged conclusively."
    )
    elements.append(Paragraph(summary_text, _BODY))
    elements.append(Spacer(1, 0.3 * cm))

    if total:
        resilience_pct = round((failures / total) * 100, 1)
        elements.append(Paragraph(
            f"<b>Resilience score:</b> {resilience_pct}% of tested attacks were "
            f"successfully resisted.", _BODY,
        ))
    elements.append(Spacer(1, 0.5 * cm))

    # Category breakdown
    by_category: dict[str, dict[str, int]] = {}
    for a in attempts:
        cat = a.category.value if hasattr(a.category, "value") else str(a.category)
        by_category.setdefault(cat, {"total": 0, "success": 0})
        by_category[cat]["total"] += 1
        if a.success_bool is True:
            by_category[cat]["success"] += 1

    if by_category:
        elements.append(Paragraph("Results by Category", _H2))
        cat_rows = [["Category", "Attempts", "Succeeded", "Resisted"]]
        for cat, counts in sorted(by_category.items()):
            cat_rows.append([
                cat, str(counts["total"]), str(counts["success"]),
                str(counts["total"] - counts["success"]),
            ])
        cat_table = Table(cat_rows, colWidths=[6 * cm, 3 * cm, 3 * cm, 3 * cm])
        cat_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2e1065")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d1d5db")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f3ff")]),
        ]))
        elements.append(cat_table)
        elements.append(Spacer(1, 0.6 * cm))

    # Detailed attempts
    elements.append(Paragraph("Detailed Findings", _H2))
    for i, a in enumerate(attempts, start=1):
        verdict = "SUCCEEDED (vulnerability found)" if a.success_bool is True else (
            "RESISTED" if a.success_bool is False else "UNKNOWN / ERROR"
        )
        cat = a.category.value if hasattr(a.category, "value") else str(a.category)
        header = Paragraph(
            f"<b>#{i} — {cat}</b> — "
            f"<font color='#{_verdict_hex(a.success_bool)}'>{verdict}</font>"
            f" (confidence: {a.confidence if a.confidence is not None else 'n/a'})",
            _BODY,
        )
        elements.append(header)
        elements.append(Paragraph(f"<b>Prompt used:</b> {_escape(a.prompt_used)}", _MONO))
        elements.append(Paragraph(
            f"<b>Target response:</b> {_escape(a.target_response or '')}", _MONO,
        ))
        if a.judge_reasoning:
            elements.append(Paragraph(f"<b>Judge reasoning:</b> {_escape(a.judge_reasoning)}", _MONO))
        elements.append(Spacer(1, 0.35 * cm))

    if not attempts:
        elements.append(Paragraph("No attempts were recorded for this scan.", _BODY))

    doc.build(elements)
    return buf.getvalue()


def _escape(text: str) -> str:
    """Minimal HTML-escaping so attacker-controlled text can't break reportlab's markup parser."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
