from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import openpyxl
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import (
    Company,
    Document,
    ExtractedFinancialMetric,
    FinancialAnomaly,
    FinancialRatio,
    ResearchReport,
    RiskAssessment,
    new_uuid,
)

settings = get_settings()


def build_research_report(
    db: Session,
    owner_id: str,
    company_id: str,
    title: Optional[str] = None,
    period_labels: Optional[List[str]] = None,
    comparison_company_ids: Optional[List[str]] = None,
) -> ResearchReport:
    company = db.query(Company).filter(Company.id == company_id, Company.owner_id == owner_id).first()
    if not company:
        raise ValueError("Company not found or access denied.")

    metrics_q = (
        db.query(ExtractedFinancialMetric, Document)
        .outerjoin(Document, Document.id == ExtractedFinancialMetric.document_id)
        .filter(ExtractedFinancialMetric.owner_id == owner_id, ExtractedFinancialMetric.company_id == company_id)
    )
    if period_labels:
        metrics_q = metrics_q.filter(ExtractedFinancialMetric.period_label.in_(period_labels))
    metric_rows = metrics_q.all()

    ratios_q = db.query(FinancialRatio).filter(
        FinancialRatio.owner_id == owner_id,
        FinancialRatio.company_id == company_id,
    )
    if period_labels:
        ratios_q = ratios_q.filter(FinancialRatio.period_label.in_(period_labels))
    ratios = ratios_q.all()

    anomalies = (
        db.query(FinancialAnomaly)
        .filter(FinancialAnomaly.owner_id == owner_id, FinancialAnomaly.company_id == company_id)
        .all()
    )
    risks = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.owner_id == owner_id, RiskAssessment.company_id == company_id)
        .all()
    )

    periods_used = sorted({m.period_label for m, _ in metric_rows})
    latest_period = periods_used[-1] if periods_used else "N/A"
    report_title = title or f"{company.name} — Financial Intelligence Research Report ({latest_period})"

    # Organize metrics by period -> key
    by_period: Dict[str, Dict[str, ExtractedFinancialMetric]] = {}
    sources_set: Dict[str, str] = {}
    for m, doc in metric_rows:
        by_period.setdefault(m.period_label, {})[m.metric_key] = m
        if doc:
            sources_set[doc.id] = f"{doc.original_filename} (Detected Period: {doc.detected_period_label or m.period_label}, Currency: {m.currency})"

    latest_m = by_period.get(latest_period, {})
    prev_period = periods_used[-2] if len(periods_used) >= 2 else None
    prev_m = by_period.get(prev_period, {}) if prev_period else {}

    def fmt_m(m_dict: Dict[str, ExtractedFinancialMetric], key: str) -> str:
        m = m_dict.get(key)
        if not m or m.raw_value is None:
            return "Unavailable"
        return f"{m.currency} {m.raw_value:,.2f} {m.unit_scale} [Page {m.source_page or '?'}]"

    def yoy_text(key: str) -> str:
        if key not in latest_m or key not in prev_m:
            return "YoY change unavailable (requires two periods)."
        c = latest_m[key].normalized_millions
        p = prev_m[key].normalized_millions
        if c is None or p is None or p == 0:
            return "YoY change unavailable."
        pct = ((c - p) / abs(p)) * 100.0
        return f"{pct:+.2f}% vs {prev_period}"

    latest_ratios = {r.ratio_key: r for r in ratios if r.period_label == latest_period}

    def fmt_r(key: str) -> str:
        r = latest_ratios.get(key)
        if not r or r.value is None:
            return "Unavailable"
        return f"{r.value:.2f}{r.unit if r.unit in ('%', 'x') else ' ' + r.unit}"

    # Comparison summary if requested
    comparison_text = "No peer companies selected for comparison."
    if comparison_company_ids:
        peer_lines = []
        for pid in comparison_company_ids:
            peer = db.query(Company).filter(Company.id == pid, Company.owner_id == owner_id).first()
            if not peer:
                continue
            p_rev = (
                db.query(ExtractedFinancialMetric)
                .filter(
                    ExtractedFinancialMetric.owner_id == owner_id,
                    ExtractedFinancialMetric.company_id == peer.id,
                    ExtractedFinancialMetric.metric_key == "revenue",
                )
                .order_by(ExtractedFinancialMetric.period_label.desc())
                .first()
            )
            peer_lines.append(
                f"{peer.name} ({peer.default_currency}): Latest Revenue = "
                + (f"{p_rev.currency} {p_rev.raw_value:,.2f} {p_rev.unit_scale} ({p_rev.period_label})" if p_rev else "Unavailable")
            )
        if peer_lines:
            comparison_text = " | ".join(peer_lines)

    latest_risks = [rk for rk in risks if rk.period_label == latest_period]
    risk_summary = (
        "; ".join(f"{rk.risk_category.replace('_', ' ').title()}: {rk.risk_level.upper()}" for rk in latest_risks)
        if latest_risks else "Insufficient data to compute risk categories."
    )

    anomaly_summary = (
        "; ".join(f"[{a.severity.upper()}] {a.title} ({a.period_label}): {a.explanation}" for a in anomalies[:6])
        if anomalies else "No statistical or rule-based anomalies flagged across available periods."
    )

    sections: Dict[str, Any] = {
        "1. Executive Summary": (
            f"Research report for {company.name} covering reporting periods: {', '.join(periods_used) or 'None'}. "
            f"Latest Revenue ({latest_period}): {fmt_m(latest_m, 'revenue')} ({yoy_text('revenue')}). "
            f"Latest Net Profit: {fmt_m(latest_m, 'net_profit')} ({yoy_text('net_profit')})."
        ),
        "2. Company Overview": (
            f"Company: {company.name} | Ticker: {company.ticker or 'N/A'} | Exchange: {company.exchange or 'N/A'} | "
            f"Sector: {company.sector or 'N/A'} | Primary Currency: {company.default_currency}."
        ),
        "3. Financial Performance": (
            f"Revenue: {fmt_m(latest_m, 'revenue')} | Operating Income: {fmt_m(latest_m, 'operating_income')} | "
            f"Net Profit: {fmt_m(latest_m, 'net_profit')} | Total Assets: {fmt_m(latest_m, 'total_assets')} | "
            f"Shareholders' Equity: {fmt_m(latest_m, 'shareholders_equity')}."
        ),
        "4. Revenue Analysis": f"Latest Revenue: {fmt_m(latest_m, 'revenue')}. Multi-period change: {yoy_text('revenue')}.",
        "5. Profitability Analysis": (
            f"Gross Profit Margin: {fmt_r('gross_profit_margin')} | Operating Margin: {fmt_r('operating_profit_margin')} | "
            f"Net Profit Margin: {fmt_r('net_profit_margin')} | ROA: {fmt_r('return_on_assets')} | ROE: {fmt_r('return_on_equity')}."
        ),
        "6. Liquidity Analysis": (
            f"Current Ratio: {fmt_r('current_ratio')} | Quick Ratio: {fmt_r('quick_ratio')} | Cash Ratio: {fmt_r('cash_ratio')}."
        ),
        "7. Solvency Analysis": (
            f"Total Debt: {fmt_m(latest_m, 'total_debt')} | Debt-to-Equity: {fmt_r('debt_to_equity')} | "
            f"Debt Ratio: {fmt_r('debt_ratio')} | Interest Coverage: {fmt_r('interest_coverage')}."
        ),
        "8. Cash Flow Analysis": (
            f"Operating Cash Flow: {fmt_m(latest_m, 'operating_cash_flow')} ({yoy_text('operating_cash_flow')}) | "
            f"CapEx: {fmt_m(latest_m, 'capital_expenditure')} | Free Cash Flow: {fmt_m(latest_m, 'free_cash_flow')}."
        ),
        "9. Financial Trend Analysis": (
            f"Periods analyzed: {', '.join(periods_used) or 'Single/None'}. Revenue trajectory: {yoy_text('revenue')}; "
            f"Net Profit trajectory: {yoy_text('net_profit')}; Debt trajectory: {yoy_text('total_debt')}."
        ),
        "10. Anomaly Detection Results": anomaly_summary,
        "11. Risk Assessment": f"Heuristic Risk Overview ({latest_period}): {risk_summary}. Note: Heuristic thresholds only, not a credit rating.",
        "12. Company Comparison": comparison_text,
        "13. Key Observations": (
            f"Total extracted line-item observations: {len(metric_rows)}. "
            f"Calculated ratios evaluated: {sum(1 for r in ratios if r.status == 'calculated')} of {len(ratios)}."
        ),
        "14. Limitations": (
            "All figures reflect uploaded source documents and user-verified values only. Unavailable inputs are never substituted with zero. "
            "FinSight AI is an educational & financial research platform, not an investment adviser."
        ),
        "15. Source References": list(sources_set.values()) or ["No document sources attached."],
    }

    report_id = new_uuid()
    pdf_file = Path(settings.REPORTS_DIR) / f"{report_id}.pdf"
    xlsx_file = Path(settings.REPORTS_DIR) / f"{report_id}.xlsx"

    # Generate PDF via ReportLab
    doc_pdf = SimpleDocTemplate(str(pdf_file), pagesize=letter, title=report_title)
    styles = getSampleStyleSheet()
    heading_style = ParagraphStyle("FSHeading", parent=styles["Heading2"], textColor=colors.HexColor("#0f172a"), spaceBefore=10, spaceAfter=4)
    body_style = ParagraphStyle("FSBody", parent=styles["BodyText"], fontSize=9.5, leading=13)

    story: List[Any] = [
        Paragraph(report_title, styles["Title"]),
        Paragraph(f"Generated by FinSight AI on {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", styles["Normal"]),
        Spacer(1, 12),
    ]
    for sec_name, sec_body in sections.items():
        story.append(Paragraph(sec_name, heading_style))
        if isinstance(sec_body, list):
            for line in sec_body:
                story.append(Paragraph(f"• {line}", body_style))
        else:
            story.append(Paragraph(str(sec_body), body_style))

    if metric_rows:
        story.append(Spacer(1, 10))
        story.append(Paragraph("Extracted Financial Metrics Table", heading_style))
        tbl_data = [["Period", "Metric", "Raw Value", "Scale", "Norm (M)", "Page"]]
        for m, _ in metric_rows[:45]:
            tbl_data.append([
                m.period_label,
                m.metric_name,
                f"{m.currency} {m.raw_value:,.2f}" if m.raw_value is not None else "N/A",
                m.unit_scale,
                f"{m.normalized_millions:,.2f}" if m.normalized_millions is not None else "N/A",
                str(m.source_page or "-"),
            ])
        t = Table(tbl_data, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ]))
        story.append(t)

    doc_pdf.build(story)

    # Generate Excel export via OpenPyXL
    wb = openpyxl.Workbook()
    ws_metrics = wb.active
    ws_metrics.title = "Financial Metrics"
    ws_metrics.append(["Period", "Category", "Metric Key", "Metric Name", "Currency", "Raw Value", "Unit Scale", "Normalized Value", "Normalized (Millions)", "Source Page", "Table Reference", "Verified"])
    for m, _ in metric_rows:
        ws_metrics.append([
            m.period_label, m.statement_category, m.metric_key, m.metric_name,
            m.currency, m.raw_value, m.unit_scale, m.normalized_value, m.normalized_millions,
            m.source_page, m.table_reference, m.is_verified,
        ])

    ws_ratios = wb.create_sheet("Financial Ratios")
    ws_ratios.append(["Period", "Category", "Ratio Name", "Value", "Unit", "Status", "Formula", "Notes"])
    for r in ratios:
        ws_ratios.append([r.period_label, r.category, r.ratio_name, r.value, r.unit, r.status, r.formula, r.calculation_notes])

    ws_risks = wb.create_sheet("Risk & Anomalies")
    ws_risks.append(["Type", "Period", "Category / Metric", "Level / Severity", "Score / Change %", "Explanation"])
    for rk in risks:
        ws_risks.append(["Risk", rk.period_label, rk.risk_category, rk.risk_level, rk.score, rk.explanation])
    for a in anomalies:
        ws_risks.append(["Anomaly", a.period_label, a.metric_name, a.severity, a.percentage_change, a.explanation])

    wb.save(str(xlsx_file))

    report = ResearchReport(
        id=report_id,
        owner_id=owner_id,
        company_id=company_id,
        title=report_title,
        period_labels=periods_used,
        comparison_company_ids=comparison_company_ids or [],
        sections_json=sections,
        pdf_path=str(pdf_file),
        excel_path=str(xlsx_file),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report
