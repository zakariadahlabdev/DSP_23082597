from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle
)


def _fmt(value, suffix=""):
    if value is None:
        return "-"
    return f"{value}{suffix}"


def _make_table(data, col_widths=None):
    table = Table(data, colWidths=col_widths, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#f8fafc")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return table


def build_diagnostic_pdf(summary, baseline):
    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleCustom",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=24,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=8
    )
    subtitle_style = ParagraphStyle(
        "SubtitleCustom",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#475569"),
        spaceAfter=12
    )
    section_style = ParagraphStyle(
        "SectionCustom",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=16,
        textColor=colors.HexColor("#1d4ed8"),
        spaceBefore=8,
        spaceAfter=8
    )
    body_style = ParagraphStyle(
        "BodyCustom",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=14,
        textColor=colors.HexColor("#111827")
    )

    story = []

    session = summary["session"]

    story.append(Paragraph("Smart Vehicle Diagnostic Report", title_style))
    story.append(Paragraph(
        "Automatically generated session summary for telemetry, anomaly detection, thermal risk analysis, and diagnostic interpretation.",
        subtitle_style
    ))

    story.append(Paragraph("Session Overview", section_style))
    overview_data = [
        ["Field", "Value"],
        ["Session ID", str(session["id"])],
        ["Source", str(session["source"])],
        ["Mode", str(session["mode"])],
        ["Status", str(session["status"])],
        ["Started At", str(session["started_at"])],
        ["Ended At", str(session.get("ended_at") or "-")],
        ["Overall Status", str(summary["overall_status"])],
        ["Health Score", f'{summary["health_score"]}/100'],
        ["Current Driving State", str(summary["driving_state_now"])],
    ]
    story.append(_make_table(overview_data, col_widths=[55 * mm, 115 * mm]))
    story.append(Spacer(1, 8))

    story.append(Paragraph("Key Recommendation", section_style))
    story.append(Paragraph(summary["recommendation"], body_style))
    story.append(Spacer(1, 8))

    story.append(Paragraph("Telemetry Statistics", section_style))
    stats_data = [
        ["Metric", "Value"],
        ["Samples", str(summary["duration_samples"])],
        ["Average Speed", _fmt(summary["avg_speed_kph"], " kph")],
        ["Maximum Speed", _fmt(summary["max_speed_kph"], " kph")],
        ["Average RPM", _fmt(summary["avg_rpm"])],
        ["Maximum RPM", _fmt(summary["max_rpm"])],
        ["Average Coolant", _fmt(summary["avg_coolant_c"], " C")],
        ["Maximum Coolant", _fmt(summary["max_coolant_c"], " C")],
        ["Alert Count", str(summary["alert_count"])],
    ]
    story.append(_make_table(stats_data, col_widths=[70 * mm, 100 * mm]))
    story.append(Spacer(1, 8))

    story.append(Paragraph("Detected Fault Categories", section_style))
    categories_text = ", ".join(summary["fault_categories"]) if summary["fault_categories"] else "None detected"
    story.append(Paragraph(categories_text, body_style))
    story.append(Spacer(1, 8))

    story.append(Paragraph("Driving State Distribution", section_style))
    state_data = [["State", "Count"]]
    for k, v in summary["state_distribution"].items():
        state_data.append([str(k), str(v)])
    story.append(_make_table(state_data, col_widths=[85 * mm, 35 * mm]))
    story.append(Spacer(1, 8))

    story.append(Paragraph("Alert Category Summary", section_style))
    alert_cat_data = [["Category", "Count"]]
    if summary["alert_categories"]:
        for k, v in summary["alert_categories"].items():
            alert_cat_data.append([str(k), str(v)])
    else:
        alert_cat_data.append(["None", "0"])
    story.append(_make_table(alert_cat_data, col_widths=[85 * mm, 35 * mm]))
    story.append(Spacer(1, 8))

    story.append(Paragraph("AI / Diagnostic Insight Summary", section_style))
    ml = summary["ml"]
    trend = summary["trend"]
    insight_data = [
        ["Diagnostic Component", "Result"],
        ["ML Enabled", str(ml.get("enabled"))],
        ["ML Anomaly Detected", str(ml.get("anomaly_detected"))],
        ["Anomaly Score", str(ml.get("anomaly_score"))],
        ["ML Confidence", _fmt(ml.get("confidence"), "%")],
        ["ML Message", str(ml.get("message"))],
        ["Trend Enabled", str(trend.get("enabled"))],
        ["Predicted Issue", str(trend.get("predicted_issue"))],
        ["Risk Level", str(trend.get("risk_level"))],
        ["Trend Slope", str(trend.get("slope"))],
        ["Trend Message", str(trend.get("message"))],
    ]
    story.append(_make_table(insight_data, col_widths=[60 * mm, 110 * mm]))
    story.append(Spacer(1, 8))

    story.append(Paragraph("Baseline Comparison", section_style))
    if baseline.get("available"):
        baseline_data = [
            ["Metric", "Delta vs Baseline"],
            ["Average Speed Delta", str(baseline.get("avg_speed_delta"))],
            ["Average RPM Delta", str(baseline.get("avg_rpm_delta"))],
            ["Average Coolant Delta", str(baseline.get("avg_coolant_delta"))],
            ["Alert Count Delta", str(baseline.get("alert_count_delta"))],
            ["Health Score Delta", str(baseline.get("health_score_delta"))],
            ["Message", str(baseline.get("message"))],
        ]
    else:
        baseline_data = [
            ["Metric", "Value"],
            ["Baseline Status", "Unavailable"],
            ["Message", str(baseline.get("message"))],
        ]
    story.append(_make_table(baseline_data, col_widths=[60 * mm, 110 * mm]))

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes