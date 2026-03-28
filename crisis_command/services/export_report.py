from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Sequence

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def export_state_report(
    output_path: str,
    state_name: str,
    crisis_level: float,
    headlines: Sequence[str],
    ai_advice: str,
    ipc_sections: Sequence[str],
) -> str:
    """
    Generate PDF report for a state analysis.
    Returns the absolute path of the generated PDF.
    """
    out = Path(output_path).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(str(out), pagesize=A4, title=f"Crisis Command Report - {state_name}")
    styles = getSampleStyleSheet()
    story = []

    title = ParagraphStyle(
        "TitleRed",
        parent=styles["Title"],
        textColor=colors.HexColor("#ff3b1d"),
        fontSize=22,
        leading=26,
    )
    heading = ParagraphStyle(
        "Heading",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#222222"),
        fontSize=14,
        leading=18,
    )
    body = ParagraphStyle(
        "Body",
        parent=styles["BodyText"],
        fontSize=10.5,
        leading=14,
    )

    story.append(Paragraph("Crisis Command - State Intelligence Report", title))
    story.append(Spacer(1, 8))
    story.append(Paragraph(f"<b>State:</b> {state_name}", body))
    story.append(Paragraph(f"<b>Crisis Level:</b> {crisis_level:.1f} / 10", body))
    story.append(Paragraph(f"<b>Generated:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", body))
    story.append(Spacer(1, 14))

    story.append(Paragraph("Top Headlines", heading))
    if headlines:
        for idx, h in enumerate(headlines[:10], start=1):
            story.append(Paragraph(f"{idx}. {h}", body))
    else:
        story.append(Paragraph("No recent headlines were available.", body))
    story.append(Spacer(1, 12))

    story.append(Paragraph("AI Advisor Analysis", heading))
    for line in (ai_advice or "").splitlines():
        clean = line.strip()
        if clean:
            story.append(Paragraph(clean, body))
    story.append(Spacer(1, 12))

    story.append(Paragraph("Legal Reference (IPC)", heading))
    if ipc_sections:
        for sec in ipc_sections:
            story.append(Paragraph(f"- {sec}", body))
    else:
        story.append(Paragraph("No IPC references available.", body))

    doc.build(story)
    return str(out)

