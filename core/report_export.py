"""PDF and HTML Situation Report (SitRep) exporter for CrisisSwarm."""
from __future__ import annotations

import html
import io
import os
from datetime import datetime, timezone
from typing import Any, Dict, List
from xml.sax.saxutils import escape as xml_escape

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    HAS_REPORTLAB = True
except ImportError:
    HAS_REPORTLAB = False


def esc(s: Any) -> str:
    """Escape dynamic text for ReportLab Paragraph XML."""
    return xml_escape(str(s if s is not None else ""))


def _register_fonts() -> tuple[str, str, bool]:
    """Register DejaVuSans fonts if present; otherwise fall back to Helvetica."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    reg_path = os.path.join(root, "fonts", "DejaVuSans.ttf")
    bold_path = os.path.join(root, "fonts", "DejaVuSans-Bold.ttf")
    if HAS_REPORTLAB and os.path.isfile(reg_path) and os.path.isfile(bold_path):
        try:
            pdfmetrics.registerFont(TTFont("DejaVuSans", reg_path))
            pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", bold_path))
            return "DejaVuSans", "DejaVuSans-Bold", True
        except Exception:
            pass
    return "Helvetica", "Helvetica-Bold", False


def _generate_html_bytes(report: Dict[str, Any]) -> bytes:
    """Render an escaped HTML SitRep fallback."""
    utc_now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    summary = html.escape(str(report.get("summary") or report.get("text_summary") or ""))
    payload = report.get("payload") or {}
    zones = payload.get("zones") or {}
    allocations = payload.get("allocations") or []
    routes = payload.get("routes") or []

    zone_rows = "".join(
        f"<tr><td>{html.escape(str(z))}</td><td>{html.escape(str(info.get('estimated_total', 0)))}</td></tr>"
        for z, info in zones.items()
        if isinstance(info, dict)
    )
    alloc_rows = "".join(
        f"<tr><td>{html.escape(str(a.get('zone', '')))}</td>"
        f"<td>{html.escape(str(a.get('ambulances', 0)))}</td>"
        f"<td>{html.escape(str(a.get('medical_teams', 0)))}</td>"
        f"<td>{html.escape(str(a.get('shelters', 0)))}</td></tr>"
        for a in allocations
    )
    route_rows = "".join(
        f"<tr><td>{html.escape(str(r.get('zone', '')))}</td>"
        f"<td>{html.escape(str(r.get('eta_minutes', '—')))}</td>"
        f"<td>{html.escape(str(r.get('status', '')))}</td></tr>"
        for r in routes
    )

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>CrisisSwarm SitRep</title></head>
<body>
<h1>CrisisSwarm Situation Report</h1>
<p><strong>Decision-support output. Not an official emergency order.</strong></p>
<p>Generated: {html.escape(utc_now)}</p>
<p>{summary}</p>
<h2>Triage Zones</h2>
<table border="1"><tr><th>Zone</th><th>Casualties</th></tr>{zone_rows}</table>
<h2>Resource Allocations</h2>
<table border="1"><tr><th>Zone</th><th>Ambulances</th><th>Medical Teams</th><th>Shelters</th></tr>{alloc_rows}</table>
<h2>Routing</h2>
<table border="1"><tr><th>Zone</th><th>ETA (min)</th><th>Status</th></tr>{route_rows}</table>
</body>
</html>"""
    return doc.encode("utf-8")


def generate_report_bytes(report: Dict[str, Any]) -> bytes:
    """Generate PDF SitRep bytes (or escaped HTML bytes if ReportLab is unavailable)."""
    if not HAS_REPORTLAB:
        return _generate_html_bytes(report)

    font_reg, font_bold, has_dejavu = _register_fonts()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CS_Title", parent=styles["Title"], fontName=font_bold, fontSize=16
    )
    body_style = ParagraphStyle(
        "CS_Body", parent=styles["Normal"], fontName=font_reg, fontSize=10
    )
    bold_style = ParagraphStyle(
        "CS_Bold", parent=styles["Normal"], fontName=font_bold, fontSize=10
    )

    utc_now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    summary = str(report.get("summary") or report.get("text_summary") or "")
    payload = report.get("payload") or {}
    zones = payload.get("zones") or {}
    allocations = payload.get("allocations") or []
    routes = payload.get("routes") or []

    story: List[Any] = [
        Paragraph(esc("CrisisSwarm Situation Report"), title_style),
        Paragraph(esc("Decision-support prototype. Outputs may be wrong. A human incident commander must verify every action."), bold_style),
        Paragraph(esc("Decision-support output. Not an official emergency order."), bold_style),
        Paragraph(esc(f"Generated: {utc_now} | Run ID: {report.get('run_id', 'N/A')}"), body_style),
        Spacer(1, 10),
        Paragraph(esc(summary), body_style),
        Spacer(1, 12),
    ]

    agent_steps = report.get("agent_steps") or []
    if agent_steps:
        story.append(Paragraph(esc("Agent Execution Summary"), bold_style))
        sdata = [[
            Paragraph(esc("Agent"), bold_style),
            Paragraph(esc("Mode"), bold_style),
            Paragraph(esc("Degraded"), bold_style),
        ]]
        for stp in agent_steps:
            sdata.append([
                Paragraph(esc(stp.get("agent", "")), body_style),
                Paragraph(esc("Groq" if stp.get("llm_used") else "Offline"), body_style),
                Paragraph(esc("Yes" if stp.get("degraded") else "No"), body_style),
            ])
        stbl = Table(sdata, colWidths=[160, 120, 120])
        stbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
        story.append(stbl)
        story.append(Spacer(1, 10))

    approval = report.get("approval")
    if isinstance(approval, dict):
        story.append(Paragraph(
            esc(f"Approval: {approval.get('decision', '')} by {approval.get('operator', '')} at {approval.get('decided_at', '')}"),
            body_style,
        ))
        story.append(Spacer(1, 10))

    if zones:
        story.append(Paragraph(esc("Triage Zones"), bold_style))
        data = [[Paragraph(esc("Zone"), bold_style), Paragraph(esc("Casualties"), bold_style)]]
        for z, info in zones.items():
            if isinstance(info, dict):
                data.append([
                    Paragraph(esc(z), body_style),
                    Paragraph(esc(info.get("estimated_total", 0)), body_style),
                ])
        tbl = Table(data, colWidths=[250, 150])
        tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
        story.append(tbl)
        story.append(Spacer(1, 10))

    if allocations:
        story.append(Paragraph(esc("Resource Allocations"), bold_style))
        data = [[
            Paragraph(esc("Zone"), bold_style),
            Paragraph(esc("Ambulances"), bold_style),
            Paragraph(esc("Medical Teams"), bold_style),
            Paragraph(esc("Shelters"), bold_style),
        ]]
        for a in allocations:
            data.append([
                Paragraph(esc(a.get("zone", "")), body_style),
                Paragraph(esc(a.get("ambulances", 0)), body_style),
                Paragraph(esc(a.get("medical_teams", 0)), body_style),
                Paragraph(esc(a.get("shelters", 0)), body_style),
            ])
        tbl = Table(data, colWidths=[150, 90, 100, 90])
        tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
        story.append(tbl)
        story.append(Spacer(1, 10))

    if routes:
        story.append(Paragraph(esc("Routing"), bold_style))
        data = [[
            Paragraph(esc("Zone"), bold_style),
            Paragraph(esc("ETA (min)"), bold_style),
            Paragraph(esc("Status"), bold_style),
        ]]
        for r in routes:
            data.append([
                Paragraph(esc(r.get("zone", "")), body_style),
                Paragraph(esc(r.get("eta_minutes", "—")), body_style),
                Paragraph(esc(r.get("status", "")), body_style),
            ])
        tbl = Table(data, colWidths=[180, 100, 120])
        tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
        story.append(tbl)
        story.append(Spacer(1, 10))

    if not has_dejavu:
        story.append(Spacer(1, 12))
        story.append(Paragraph(esc("Non-Latin characters may not display"), body_style))

    doc.build(story)
    return buf.getvalue()
