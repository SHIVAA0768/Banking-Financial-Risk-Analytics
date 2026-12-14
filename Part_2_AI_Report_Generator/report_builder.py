"""
Word (.docx, first priority) and PDF report creation (Q22).

Both outputs are rendered from the same list of sections, so they always match.
Block types: ("p", text) ("h", subheading) ("bullets", [text]) ("table", DataFrame) ("image", png_bytes, caption)
             ("note", text)
"""
from __future__ import annotations
import io
import re
from datetime import date
from xml.sax.saxutils import escape
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import config
import analysis
from utils import fmt_kpi, fmt_money


# --------------------------------------------------------------------------
# Charts
# --------------------------------------------------------------------------
def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", dpi=150)
    plt.close(fig)
    return buf.getvalue()


def _bar(df, x, y, title, ylabel):
    fig, ax = plt.subplots(figsize=(7, 3.2))
    ax.bar(df[x].astype(str), df[y], color="#1F4E79")
    ax.set_title(title, fontsize=11)
    ax.set_ylabel(ylabel, fontsize=8)
    ax.tick_params(axis="x", rotation=30, labelsize=8)
    ax.ticklabel_format(axis="y", style="plain")
    ax.tick_params(axis="y", labelsize=8)
    return _png(fig)


def make_charts(res) -> dict:
    t, charts = res.tables, {}
    b = t["branch"].sort_values("Outstanding_Amount", ascending=False)
    charts["branch"] = _bar(b, "Branch_Name", "Outstanding_Amount",
                            "Outstanding amount by branch", f"Amount ({config.CURRENCY})")
    lt = t["loan_type"]
    if lt["Loan_Type"].nunique() > 1:
        charts["loan_type"] = _bar(lt, "Loan_Type", "Loan_Amount",
                                   "Total loan amount by loan category", f"Amount ({config.CURRENCY})")
    if "monthly" in t:
        mt = t["monthly"]
        fig, ax = plt.subplots(figsize=(7, 3.2))
        ax.plot(mt["Month"], mt["Amount_Due"], marker="o", label="Amount due", color="#7F7F7F")
        ax.plot(mt["Month"], mt["Repayments_Received"], marker="o", label="Repayments received", color="#1F4E79")
        ax.plot(mt["Month"], mt["Outstanding_Amount"], marker="o", label="Outstanding", color="#C00000")
        ax.set_title("Monthly repayment trend", fontsize=11)
        ax.legend(fontsize=8)
        ax.tick_params(axis="x", rotation=45, labelsize=8)
        ax.tick_params(axis="y", labelsize=8)
        ax.ticklabel_format(axis="y", style="plain")
        charts["monthly"] = _png(fig)
    if "risk" in t:
        charts["risk"] = _bar(t["risk"], "Risk_Category", "Loans", "Loans by simplified risk category", "Loans")
    return charts


# --------------------------------------------------------------------------
# Section assembly (shared by DOCX and PDF)
# --------------------------------------------------------------------------
def _ai_blocks(text: str) -> list:
    """Convert light markdown from the model into paragraph / bullet blocks."""
    blocks, bullets = [], []
    for raw in (text or "").splitlines():
        stripped = raw.strip()
        is_head = (re.fullmatch(r"\*\*[^*]+\*\*:?", stripped) is not None) or stripped.startswith("#")
        line = re.sub(r"\*\*|__|`", "", raw).strip()
        line = re.sub(r"^#+\s*", "", line).strip("_ ")
        if not line:
            continue
        m = re.match(r"^(?:[-*\u2022]|\d+[.)])\s+(.*)", raw.strip().replace("**", ""))
        if is_head and line:
            if bullets:
                blocks.append(("bullets", bullets)); bullets = []
            blocks.append(("h", re.sub(r"^#+\s*", "", line).rstrip(":")))
        elif m or raw.startswith("  - "):
            bullets.append(m.group(1) if m else line.lstrip("- "))
        else:
            if bullets:
                blocks.append(("bullets", bullets)); bullets = []
            blocks.append(("p", line))
    if bullets:
        blocks.append(("bullets", bullets))
    return blocks


def _kpi_table(res, keys) -> pd.DataFrame:
    return pd.DataFrame([{"Metric": config.KPI_LABELS[k][0], "Value": fmt_kpi(k, res.kpis[k])} for k in keys])


def assemble_sections(res, ai: dict, reporting_period: str | None = None, charts: dict | None = None) -> list:
    t, k = res.tables, res.kpis
    charts = charts or {}
    period = reporting_period or res.reporting_period
    S = []

    S.append({"title": "Executive Summary", "blocks":
              [("note", "AI-generated summary of Python-calculated figures. Requires human review.")]
              + _ai_blocks(ai.get("executive_summary", "Not generated."))})

    blocks = [("table", _kpi_table(res, ["total_customers", "total_loans", "total_loan_amount",
                                         "average_loan_amount"])),
              ("p", f"Amounts are in {config.CURRENCY}.")]
    lt = t["loan_type"][["Loan_Type", "Loans", "Loan_Amount"]]
    blocks += [("p", "Loan-category breakdown (in-scope loans):"), ("table", analysis.pretty(lt))]
    if "loan_type" in charts:
        blocks.append(("image", charts["loan_type"], "Total loan amount by loan category"))
    blocks += [("p", "Loan status summary (all loans in the workbook):"), ("table", analysis.pretty(t["status"]))]
    S.append({"title": "Portfolio Overview", "blocks": blocks})

    blocks = [("table", _kpi_table(res, ["total_amount_due", "repayments_received", "outstanding_amount",
                                         "collection_rate_pct", "overdue_loan_count", "overdue_percentage",
                                         "overdue_balance"]))]
    if "monthly" in t:
        blocks += [("p", "Monthly repayment summary:"), ("table", analysis.pretty(t["monthly"])),
                   ("image", charts["monthly"], "Monthly repayment trend")] if "monthly" in charts else \
                  [("p", "Monthly repayment summary:"), ("table", analysis.pretty(t["monthly"]))]
    else:
        blocks.append(("p", "Monthly trend: Not available in the supplied data."))
    S.append({"title": "Repayment Performance", "blocks": blocks})

    cols = [c for c in ["Branch_Name", "Customers", "Loans", "Loan_Amount", "Repayments_Received",
                        "Outstanding_Amount", "Overdue_Loans", "Overdue_Pct", "Overdue_Balance"]
            if c in t["branch"].columns]
    blocks = [("table", analysis.pretty(t["branch"][cols]))]
    if "branch" in charts:
        blocks.append(("image", charts["branch"], "Outstanding amount by branch"))
    S.append({"title": "Branch Performance", "blocks": blocks})

    if "risk" in t:
        blocks = [("table", analysis.pretty(t["risk"])),
                  ("p", "Risk categories are simplified project indicators taken from Part 1 (latest category per "
                        "loan). They are not official credit-risk grades or regulatory classifications.")]
        if "risk" in charts:
            blocks.insert(1, ("image", charts["risk"], "Loans by simplified risk category"))
    else:
        blocks = [("p", "Risk distribution: Not available in the supplied data.")]
    S.append({"title": "Risk Observations", "blocks": blocks})

    obs = pd.DataFrame([{"ID": o["ID"], "Observation (calculated by Python)": o["Observation"]}
                        for o in res.observations])
    S.append({"title": "Management Insights", "blocks":
              [("table", obs), ("note", "AI-generated interpretation - possible explanations, not proven causes.")]
              + _ai_blocks(ai.get("insights", "Not generated."))})

    S.append({"title": "Recommendations", "blocks":
              [("note", "AI-generated suggestions for areas to review. Each relies on a numbered observation.")]
              + _ai_blocks(ai.get("recommendations", "Not generated."))})

    defs = [f"{config.KPI_LABELS.get(key, (key,))[0]}: {txt}" for key, txt in config.KPI_DEFINITIONS.items()]
    n_anom = len(res.anomalies)
    S.append({"title": "Methodology and Limitations", "blocks": [
        ("p", f"Data period: {period}. All figures were calculated in Python (Pandas) from the uploaded workbook; "
              "the AI model only explains the calculated summaries."),
        ("p", "Metric definitions:"), ("bullets", defs),
        ("p", "Data-quality notes:"),
        ("bullets", (res.notes or ["No data-quality notes."]) +
         [f"{n_anom} record(s) were flagged by simple anomaly rules; a flag is not proof of fraud."]),
        ("p", config.SYNTHETIC_DISCLAIMER), ("p", config.HUMAN_REVIEW_STATEMENT)]})
    return S


# --------------------------------------------------------------------------
# DOCX
# --------------------------------------------------------------------------
def build_docx_report(res, ai: dict, reporting_period: str | None = None, include_charts: bool = True) -> bytes:
    from docx import Document
    from docx.shared import Inches, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    charts = make_charts(res) if include_charts else {}
    sections = assemble_sections(res, ai, reporting_period, charts)
    period = reporting_period or res.reporting_period

    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.5)

    for _ in range(4):
        doc.add_paragraph()
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("Banking & Financial Risk Analytics"); r.bold = True; r.font.size = Pt(26)
    r.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run("Monthly Management Report").font.size = Pt(18)
    doc.add_paragraph()
    info = doc.add_table(rows=0, cols=2); info.style = "Light List Accent 1"
    for a, b in [("Project", "Banking & Financial Risk Analytics - Part 2 (AI Report Generator)"),
                 ("Reporting period", period), ("Generated on", f"{date.today():%d %B %Y}"),
                 ("Data", "Synthetic training data"),
                 ("Status", "DRAFT - requires human review")]:
        row = info.add_row().cells; row[0].text, row[1].text = a, b
    doc.add_paragraph()
    p = doc.add_paragraph(config.SYNTHETIC_DISCLAIMER); p.runs[0].italic = True
    doc.add_page_break()

    for sec in sections:
        doc.add_heading(sec["title"], level=1)
        for blk in sec["blocks"]:
            kind = blk[0]
            if kind == "p":
                doc.add_paragraph(blk[1])
            elif kind == "h":
                doc.add_heading(blk[1], level=2)
            elif kind == "note":
                p = doc.add_paragraph(); r = p.add_run(blk[1]); r.italic = True
                r.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
            elif kind == "bullets":
                for item in blk[1]:
                    doc.add_paragraph(str(item), style="List Bullet")
            elif kind == "table":
                _docx_table(doc, blk[1])
            elif kind == "image":
                doc.add_picture(io.BytesIO(blk[1]), width=Inches(6.0))
                doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                cap = doc.add_paragraph(blk[2]); cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cap.runs[0].italic = True; cap.runs[0].font.size = Pt(8.5)

    out = io.BytesIO(); doc.save(out)
    return out.getvalue()


def _docx_table(doc, df: pd.DataFrame):
    from docx.shared import Pt
    tbl = doc.add_table(rows=1, cols=len(df.columns)); tbl.style = "Light Grid Accent 1"
    size = Pt(7.5) if len(df.columns) > 6 else Pt(9)
    for i, c in enumerate(df.columns):
        cell = tbl.rows[0].cells[i]; cell.text = str(c).replace("_", " ")
        for r in cell.paragraphs[0].runs:
            r.bold = True; r.font.size = size
    for _, row in df.iterrows():
        cells = tbl.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = "" if pd.isna(v) else str(v)
            for r in cells[i].paragraphs[0].runs:
                r.font.size = size
    doc.add_paragraph()


# --------------------------------------------------------------------------
# PDF (optional - needs reportlab)
# --------------------------------------------------------------------------
def build_pdf_report(res, ai: dict, reporting_period: str | None = None, include_charts: bool = True) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
                                    Image, PageBreak, ListFlowable, ListItem)

    charts = make_charts(res) if include_charts else {}
    sections = assemble_sections(res, ai, reporting_period, charts)
    period = reporting_period or res.reporting_period
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.5, leading=13)
    note = ParagraphStyle("n", parent=body, textColor=colors.grey, fontName="Helvetica-Oblique")
    cell = ParagraphStyle("c", parent=body, fontSize=7, leading=8.5)
    cellh = ParagraphStyle("ch", parent=cell, fontName="Helvetica-Bold", textColor=colors.white)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.5 * cm,
                            title="Monthly Management Report", author="Risk Analytics AI")
    story = [Spacer(1, 3 * cm), Paragraph("Banking &amp; Financial Risk Analytics", ss["Title"]),
             Paragraph("Monthly Management Report", ss["Heading2"]), Spacer(1, 0.5 * cm),
             Paragraph(f"Reporting period: {escape(period)}", body),
             Paragraph(f"Generated on: {date.today():%d %B %Y}", body),
             Paragraph("Status: DRAFT - requires human review", body), Spacer(1, 0.5 * cm),
             Paragraph(escape(config.SYNTHETIC_DISCLAIMER), note), PageBreak()]

    for sec in sections:
        story.append(Paragraph(escape(sec["title"]), ss["Heading1"]))
        for blk in sec["blocks"]:
            kind = blk[0]
            if kind == "p":
                story.append(Paragraph(escape(blk[1]), body))
            elif kind == "h":
                story.append(Paragraph(escape(blk[1]), ss["Heading3"]))
            elif kind == "note":
                story.append(Paragraph(escape(blk[1]), note))
            elif kind == "bullets":
                story.append(ListFlowable([ListItem(Paragraph(escape(str(i)), body)) for i in blk[1]],
                                          bulletType="bullet", leftIndent=14))
            elif kind == "table":
                df = blk[1]
                data = [[Paragraph(escape(str(c).replace("_", " ")), cellh) for c in df.columns]]
                for _, r in df.iterrows():
                    data.append([Paragraph(escape("" if pd.isna(v) else str(v)), cell) for v in r])
                avail = landscape(A4)[0] - 3 * cm
                widths = [avail * 0.85 / len(df.columns)] * len(df.columns) if len(df.columns) > 2 else None
                if "Observation (calculated by Python)" in df.columns:
                    widths = [avail * 0.07, avail * 0.93]
                t = Table(data, colWidths=widths, repeatRows=1)
                t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")),
                                       ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                                       ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6FA")]),
                                       ("VALIGN", (0, 0), (-1, -1), "TOP")]))
                story += [t, Spacer(1, 0.3 * cm)]
            elif kind == "image":
                story += [Image(io.BytesIO(blk[1]), width=15 * cm, height=15 * cm * 3.2 / 7),
                          Paragraph(escape(blk[2]), note)]
    doc.build(story)
    return buf.getvalue()
