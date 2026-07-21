from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


INK = colors.HexColor("#17243A")
MUTED = colors.HexColor("#586A83")
LINE = colors.HexColor("#D8E0EA")
PANEL = colors.HexColor("#F3F6FA")
BLUE = colors.HexColor("#1E65A7")
GREEN = colors.HexColor("#087F5B")
AMBER = colors.HexColor("#B26A00")
RED = colors.HexColor("#B4233A")


def _register_fonts() -> tuple[str, str]:
    regular = Path("C:/Windows/Fonts/arial.ttf")
    bold = Path("C:/Windows/Fonts/arialbd.ttf")
    if regular.exists() and bold.exists():
        if "AegisArial" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("AegisArial", str(regular)))
            pdfmetrics.registerFont(TTFont("AegisArial-Bold", str(bold)))
        return "AegisArial", "AegisArial-Bold"
    return "Helvetica", "Helvetica-Bold"


def _text(value: Any) -> str:
    if value is None or value == "":
        return "Unavailable"
    return escape(str(value))


def _styles() -> dict[str, ParagraphStyle]:
    regular, bold = _register_fonts()
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("AegisTitle", parent=base["Title"], fontName=bold, fontSize=20, leading=24, textColor=INK, alignment=TA_LEFT, spaceAfter=2 * mm),
        "subtitle": ParagraphStyle("AegisSubtitle", parent=base["Normal"], fontName=regular, fontSize=8.5, leading=12, textColor=MUTED),
        "section": ParagraphStyle("AegisSection", parent=base["Heading2"], fontName=bold, fontSize=10.5, leading=13, textColor=INK, spaceBefore=4 * mm, spaceAfter=2 * mm),
        "body": ParagraphStyle("AegisBody", parent=base["BodyText"], fontName=regular, fontSize=8.5, leading=12, textColor=INK),
        "small": ParagraphStyle("AegisSmall", parent=base["BodyText"], fontName=regular, fontSize=7.5, leading=10, textColor=MUTED),
        "label": ParagraphStyle("AegisLabel", parent=base["BodyText"], fontName=bold, fontSize=7.5, leading=10, textColor=MUTED),
        "center": ParagraphStyle("AegisCenter", parent=base["BodyText"], fontName=bold, fontSize=8.5, leading=11, alignment=TA_CENTER, textColor=INK),
    }


def _page(canvas, doc) -> None:
    regular, _ = _register_fonts()
    width, height = A4
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.line(18 * mm, 15 * mm, width - 18 * mm, 15 * mm)
    canvas.setFont(regular, 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 9.5 * mm, "AEGIS - Decision support, not investment advice")
    canvas.drawRightString(width - 18 * mm, 9.5 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _table(rows: list[list[Any]], widths: list[float], *, header: bool = False) -> Table:
    regular, bold = _register_fonts()
    table = Table(rows, colWidths=widths, hAlign="LEFT", repeatRows=1 if header else 0)
    commands = [
        ("FONTNAME", (0, 0), (-1, -1), regular),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("LEADING", (0, 0), (-1, -1), 11),
        ("TEXTCOLOR", (0, 0), (-1, -1), INK),
        ("GRID", (0, 0), (-1, -1), 0.45, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    if header:
        commands.extend([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E7EEF7")),
            ("FONTNAME", (0, 0), (-1, 0), bold),
        ])
    else:
        commands.extend([
            ("BACKGROUND", (0, 0), (0, -1), PANEL),
            ("FONTNAME", (0, 0), (0, -1), bold),
            ("TEXTCOLOR", (0, 0), (0, -1), MUTED),
        ])
    table.setStyle(TableStyle(commands))
    return table


def build_decision_pdf(data: dict[str, Any]) -> bytes:
    styles = _styles()
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=17 * mm,
        bottomMargin=21 * mm,
        title=f"Aegis Decision Evidence - {data.get('instrument', '')}",
        author="Aegis Trading Fair Value & Risk Terminal",
    )
    status = str(data.get("status", "WARN"))
    status_color = {"PASS": GREEN, "WARN": AMBER, "FAIL": RED}.get(status, AMBER)
    created_at = str(data.get("created_at", ""))
    try:
        created_at = datetime.fromisoformat(created_at).strftime("%Y-%m-%d %H:%M:%S UTC")
    except ValueError:
        pass
    result = data.get("result") or {}
    valuation = result.get("valuation") or {}
    decision = result.get("decision") or {}
    opportunity = valuation.get("opportunity") or {}
    sensitivities = valuation.get("sensitivities") or {}
    snapshot = data.get("snapshot") or {}
    market = snapshot.get("market") or {}

    story: list[Any] = [
        Paragraph("AEGIS DECISION EVIDENCE", styles["subtitle"]),
        Paragraph(f"{_text(data.get('instrument'))} - {_text(data.get('horizon'))}", styles["title"]),
    ]
    status_box = Table([[Paragraph(status, styles["center"]), Paragraph(f"Saved {_text(created_at)}", styles["small"]) ]], colWidths=[28 * mm, 145 * mm])
    status_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), colors.Color(status_color.red, status_color.green, status_color.blue, alpha=0.13)),
        ("BOX", (0, 0), (0, 0), 0.8, status_color),
        ("TEXTCOLOR", (0, 0), (0, 0), status_color),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([status_box, Paragraph("Decision case", styles["section"])])
    story.append(_table([
        ["Thesis", Paragraph(_text(data.get("thesis")), styles["body"])],
        ["Invalidation", Paragraph(_text(data.get("invalidation_condition")), styles["body"])],
        ["Target / stop", f"{_text(data.get('target_rate'))} / {_text(data.get('stop_rate'))}"],
        ["Model version", _text(data.get("model_version"))],
    ], [39 * mm, 134 * mm]))

    story.append(Paragraph("Opportunity, risk and evidence", styles["section"]))
    pillars = [
        ["Pillar", "Status", "Key measure"],
        ["Opportunity", _text(decision.get("opportunity_status")), f"Executable edge: {_text(opportunity.get('executable_edge_bps'))} bps"],
        ["Risk", _text(decision.get("risk_status")), f"PV: {_text(valuation.get('present_value_quote'))} {_text(valuation.get('settlement_currency'))}"],
        ["Evidence quality", _text(decision.get("evidence_status")), f"Source: {_text(market.get('source_name'))}"],
    ]
    story.append(_table(pillars, [42 * mm, 31 * mm, 100 * mm], header=True))

    story.append(Paragraph("Valuation and sensitivities", styles["section"]))
    story.append(_table([
        ["Fair forward", _text(valuation.get("fair_forward")), "Fair-value range", f"{_text(valuation.get('fair_value_low'))} - {_text(valuation.get('fair_value_high'))}"],
        ["Market entry", _text(opportunity.get("market_entry")), "Breakeven", _text(opportunity.get("breakeven_rate"))],
        ["FX delta", _text(sensitivities.get("fx_delta_quote_per_spot_unit")), "Basis PV01", _text(sensitivities.get("basis_pv01_quote"))],
        ["Base curve PV01", _text(sensitivities.get("base_curve_pv01_quote")), "Quote curve PV01", _text(sensitivities.get("quote_curve_pv01_quote"))],
    ], [32 * mm, 54.5 * mm, 32 * mm, 54.5 * mm]))

    reasons = decision.get("reasons") or []
    reason_flow = [Paragraph(f"{index}. {_text(reason)}", styles["body"]) for index, reason in enumerate(reasons, start=1)]
    story.append(KeepTogether([Paragraph("Decision rationale", styles["section"]), *reason_flow] if reason_flow else [Paragraph("Decision rationale", styles["section"]), Paragraph("No rationale stored.", styles["body"]) ]))

    story.append(Paragraph("Data lineage", styles["section"]))
    story.append(_table([
        ["Source", _text(market.get("source_name"))],
        ["Source kind", _text(market.get("source_kind"))],
        ["Observed / expires", f"{_text(market.get('observed_at'))} / {_text(market.get('expires_at'))}"],
        ["Pair / tenor", f"{_text(market.get('pair'))} / {_text(market.get('tenor'))}"],
    ], [39 * mm, 134 * mm]))
    story.extend([
        Spacer(1, 4 * mm),
        Paragraph("Limitations", styles["section"]),
        Paragraph("This report preserves the stored decision snapshot and model output. It does not refresh market data, execute an order, or provide investment advice. Synthetic/reference data is not an executable quote.", styles["small"]),
    ])
    document.build(story, onFirstPage=_page, onLaterPages=_page)
    return buffer.getvalue()
