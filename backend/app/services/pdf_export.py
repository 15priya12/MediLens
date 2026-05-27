from __future__ import annotations

import json
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..models import DietPlan


def diet_plan_pdf_bytes(plan: DietPlan) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), rightMargin=24, leftMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    story = []
    parsed = _parse_plan(plan)

    story.append(Paragraph(parsed.get("title", "7-day meal plan"), styles["Title"]))
    story.append(Paragraph(parsed.get("goal", plan.goals or ""), styles["BodyText"]))
    story.append(Spacer(1, 12))

    rows = [["Day", "Breakfast", "Lunch", "Snack", "Dinner"]]
    for day in parsed.get("days", []):
        rows.append([day.get("day", ""), day.get("breakfast", ""), day.get("lunch", ""), day.get("snack", ""), day.get("dinner", "")])
    table = Table(rows, repeatRows=1, colWidths=[50, 140, 160, 130, 160])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dfecec")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#aebdc2")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7f9fa")]),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 12))

    story.append(Paragraph("Lab priorities", styles["Heading2"]))
    for item in parsed.get("lab_priorities", []):
        story.append(Paragraph(f"- {item}", styles["BodyText"]))

    story.append(Spacer(1, 8))
    story.append(Paragraph("Recipes", styles["Heading2"]))
    for recipe in parsed.get("recipes", []):
        story.append(Paragraph(f"{recipe.get('title', '')}: {recipe.get('url', '')}", styles["BodyText"]))

    story.append(Spacer(1, 8))
    story.append(Paragraph(parsed.get("disclaimer", "Research/demo only."), styles["Italic"]))
    doc.build(story)
    return buffer.getvalue()


def _parse_plan(plan: DietPlan) -> dict:
    if plan.plan_json:
        try:
            data = json.loads(plan.plan_json)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
    return {"title": "Meal plan", "goal": plan.goals, "days": [], "recipes": [], "lab_priorities": [], "disclaimer": plan.plan_text}
