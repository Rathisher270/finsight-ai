import csv
from datetime import datetime, timezone
import io
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.rate_limit import rate_limit_dependency
from app.database.session import get_db
from app.financial.normalizer import canonical_unit_scale, normalize_value
from app.models.entities import (
    Company,
    Conversation,
    Document,
    ExtractedFinancialMetric,
    FinancialAnomaly,
    FinancialRatio,
    ResearchReport,
    RiskAssessment,
    User,
)
from app.services.analysis_pipeline import _period_sort_key, recompute_company_analytics, seed_demo_workspace

router = APIRouter(prefix="/api/financial", tags=["Financial Analysis"], dependencies=[Depends(rate_limit_dependency)])


class MetricUpdateRequest(BaseModel):
    raw_value: Optional[float] = None
    unit_scale: Optional[str] = None
    currency: Optional[str] = Field(default=None, max_length=10)
    period_label: Optional[str] = Field(default=None, max_length=40)
    is_verified: Optional[bool] = True


class AnomalyReviewRequest(BaseModel):
    review_status: str = Field(..., pattern="^(open|investigated|dismissed)$")
    reviewer_notes: Optional[str] = Field(default=None, max_length=1000)
    dismiss_reason: Optional[str] = Field(default=None, max_length=500)


@router.get("/dashboard")
def get_dashboard_overview(
    company_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs_q = db.query(Document).filter(Document.owner_id == current_user.id)
    companies = db.query(Company).filter(Company.owner_id == current_user.id).order_by(Company.created_at.desc()).all()
    reports = db.query(ResearchReport).filter(ResearchReport.owner_id == current_user.id).order_by(ResearchReport.created_at.desc()).all()
    convs = db.query(Conversation).filter(Conversation.owner_id == current_user.id).order_by(Conversation.updated_at.desc()).all()
    anomalies = db.query(FinancialAnomaly).filter(FinancialAnomaly.owner_id == current_user.id).order_by(FinancialAnomaly.created_at.desc()).all()
    risks = db.query(RiskAssessment).filter(RiskAssessment.owner_id == current_user.id).all()

    docs = docs_q.order_by(Document.created_at.desc()).all()
    analyzed_docs = sum(1 for d in docs if d.status in {"completed", "partial"})
    open_alerts = [a for a in anomalies if a.review_status == "open"]

    # Pick active company for financial insights trend chart
    target_company = None
    if company_id:
        target_company = next((c for c in companies if c.id == company_id), None)
    elif companies:
        target_company = companies[0]

    insights_series: List[Dict[str, Any]] = []
    if target_company:
        c_metrics = (
            db.query(ExtractedFinancialMetric)
            .filter(ExtractedFinancialMetric.owner_id == current_user.id, ExtractedFinancialMetric.company_id == target_company.id)
            .all()
        )
        by_p: Dict[str, Dict[str, float]] = {}
        for m in c_metrics:
            if m.normalized_millions is not None:
                by_p.setdefault(m.period_label, {})[m.metric_key] = m.normalized_millions
        for p_lbl in sorted(by_p.keys(), key=_period_sort_key):
            pm = by_p[p_lbl]
            insights_series.append({
                "period": p_lbl,
                "revenue": pm.get("revenue"),
                "net_profit": pm.get("net_profit"),
                "total_debt": pm.get("total_debt"),
                "operating_cash_flow": pm.get("operating_cash_flow"),
            })

    # Risk distribution across latest assessments
    risk_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "insufficient_data": 0}
    for rk in risks:
        if rk.risk_level in risk_counts:
            risk_counts[rk.risk_level] += 1

    has_demo_data = any(c.is_demo for c in companies)

    return {
        "overview_cards": {
            "total_documents_analyzed": analyzed_docs,
            "total_documents": len(docs),
            "companies_tracked": len(companies),
            "reports_generated": len(reports),
            "financial_risk_alerts": len(open_alerts),
        },
        "has_demo_data": has_demo_data,
        "companies": [
            {
                "id": c.id,
                "name": c.name,
                "ticker": c.ticker,
                "currency": c.default_currency,
                "sector": c.sector,
                "is_demo": c.is_demo,
            }
            for c in companies
        ],
        "active_company": {
            "id": target_company.id,
            "name": target_company.name,
            "currency": target_company.default_currency,
            "is_demo": target_company.is_demo,
        } if target_company else None,
        "financial_insights": insights_series,
        "risk_monitoring": {
            "counts": risk_counts,
            "recent_anomalies": [
                {
                    "id": a.id,
                    "title": a.title,
                    "company_id": a.company_id,
                    "period_label": a.period_label,
                    "metric_name": a.metric_name,
                    "severity": a.severity,
                    "percentage_change": a.percentage_change,
                    "review_status": a.review_status,
                }
                for a in open_alerts[:5]
            ],
        },
        "recent_activity": {
            "documents": [
                {
                    "id": d.id,
                    "filename": d.original_filename,
                    "status": d.status,
                    "company_name": d.detected_company_name,
                    "created_at": d.created_at,
                }
                for d in docs[:5]
            ],
            "conversations": [
                {
                    "id": cv.id,
                    "title": cv.title,
                    "updated_at": cv.updated_at,
                }
                for cv in convs[:5]
            ],
            "reports": [
                {
                    "id": rp.id,
                    "title": rp.title,
                    "created_at": rp.created_at,
                }
                for rp in reports[:5]
            ],
        },
    }


@router.post("/demo/seed")
def load_demo_workspace(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    res = seed_demo_workspace(db, current_user)
    return {"message": "Demo workspace loaded.", **res}


@router.delete("/demo")
def clear_demo_workspace(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    demo_companies = db.query(Company).filter(Company.owner_id == current_user.id, Company.is_demo.is_(True)).all()
    demo_docs = db.query(Document).filter(Document.owner_id == current_user.id, Document.is_demo.is_(True)).all()
    for d in demo_docs:
        db.delete(d)
    for c in demo_companies:
        db.delete(c)
    db.commit()
    return {"message": "Demo workspace cleared."}


@router.get("/companies")
def list_companies(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    companies = db.query(Company).filter(Company.owner_id == current_user.id).order_by(Company.name.asc()).all()
    return {
        "items": [
            {
                "id": c.id,
                "name": c.name,
                "ticker": c.ticker,
                "exchange": c.exchange,
                "sector": c.sector,
                "country": c.country,
                "default_currency": c.default_currency,
                "is_demo": c.is_demo,
            }
            for c in companies
        ]
    }


@router.get("/metrics")
def list_financial_metrics(
    company_id: Optional[str] = Query(None),
    period_label: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(ExtractedFinancialMetric, Company, Document)
        .join(Company, Company.id == ExtractedFinancialMetric.company_id)
        .outerjoin(Document, Document.id == ExtractedFinancialMetric.document_id)
        .filter(ExtractedFinancialMetric.owner_id == current_user.id)
    )
    if company_id:
        q = q.filter(ExtractedFinancialMetric.company_id == company_id)
    if period_label and period_label != "all":
        q = q.filter(ExtractedFinancialMetric.period_label == period_label)
    if category and category != "all":
        q = q.filter(ExtractedFinancialMetric.statement_category == category)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            (ExtractedFinancialMetric.metric_name.ilike(like))
            | (Company.name.ilike(like))
        )

    rows = q.order_by(Company.name.asc(), ExtractedFinancialMetric.period_label.desc(), ExtractedFinancialMetric.statement_category).all()
    return {
        "items": [
            {
                "id": m.id,
                "company_id": m.company_id,
                "company_name": comp.name,
                "document_id": m.document_id,
                "document_name": doc.original_filename if doc else None,
                "statement_category": m.statement_category,
                "metric_key": m.metric_key,
                "metric_name": m.metric_name,
                "period_label": m.period_label,
                "period_type": m.period_type,
                "raw_value": m.raw_value,
                "currency": m.currency,
                "unit_scale": m.unit_scale,
                "normalized_value": m.normalized_value,
                "normalized_millions": m.normalized_millions,
                "source_page": m.source_page,
                "table_reference": m.table_reference,
                "source_snippet": m.source_snippet,
                "extraction_confidence": m.extraction_confidence,
                "data_origin": m.data_origin,
                "is_verified": m.is_verified,
            }
            for m, comp, doc in rows
        ]
    }


@router.put("/metrics/{metric_id}")
def verify_or_correct_metric(
    metric_id: str,
    payload: MetricUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    metric = (
        db.query(ExtractedFinancialMetric)
        .filter(ExtractedFinancialMetric.id == metric_id, ExtractedFinancialMetric.owner_id == current_user.id)
        .first()
    )
    if not metric:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Financial metric not found.")

    if payload.unit_scale is not None:
        metric.unit_scale = canonical_unit_scale(payload.unit_scale)
    if payload.raw_value is not None:
        metric.raw_value = payload.raw_value
    if payload.currency is not None:
        metric.currency = payload.currency.upper().strip()
    if payload.period_label is not None:
        metric.period_label = payload.period_label.upper().strip()

    norm_val, norm_mil = normalize_value(metric.raw_value, metric.unit_scale)
    metric.normalized_value = norm_val
    metric.normalized_millions = norm_mil
    if payload.is_verified is not None:
        metric.is_verified = payload.is_verified
        if payload.is_verified:
            metric.data_origin = "user_verified"
            metric.verified_by = current_user.id
            metric.verified_at = datetime.now(timezone.utc)

    db.commit()
    recompute_company_analytics(db, current_user.id, metric.company_id)
    db.refresh(metric)

    return {
        "id": metric.id,
        "raw_value": metric.raw_value,
        "unit_scale": metric.unit_scale,
        "normalized_value": metric.normalized_value,
        "normalized_millions": metric.normalized_millions,
        "is_verified": metric.is_verified,
        "data_origin": metric.data_origin,
    }


@router.get("/ratios")
def list_financial_ratios(
    company_id: Optional[str] = Query(None),
    period_label: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(FinancialRatio, Company)
        .join(Company, Company.id == FinancialRatio.company_id)
        .filter(FinancialRatio.owner_id == current_user.id)
    )
    if company_id:
        q = q.filter(FinancialRatio.company_id == company_id)
    if period_label and period_label != "all":
        q = q.filter(FinancialRatio.period_label == period_label)
    if category and category != "all":
        q = q.filter(FinancialRatio.category == category)

    rows = q.order_by(Company.name.asc(), FinancialRatio.period_label.desc(), FinancialRatio.category).all()
    return {
        "items": [
            {
                "id": r.id,
                "company_id": r.company_id,
                "company_name": comp.name,
                "period_label": r.period_label,
                "category": r.category,
                "ratio_key": r.ratio_key,
                "ratio_name": r.ratio_name,
                "value": r.value,
                "unit": r.unit,
                "formula": r.formula,
                "inputs_used": r.inputs_used or {},
                "missing_inputs": r.missing_inputs or [],
                "calculation_notes": r.calculation_notes,
                "simple_explanation": r.simple_explanation,
                "professional_explanation": r.professional_explanation,
                "source_references": r.source_references or [],
                "status": r.status,
            }
            for r, comp in rows
        ]
    }


@router.get("/trends")
def get_financial_trends(
    company_id: Optional[str] = Query(None),
    period_type: str = Query("all"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    companies = db.query(Company).filter(Company.owner_id == current_user.id).all()
    if not companies:
        return {"company": None, "series": [], "explanations": []}

    target = next((c for c in companies if c.id == company_id), companies[0]) if company_id else companies[0]
    q = db.query(ExtractedFinancialMetric).filter(
        ExtractedFinancialMetric.owner_id == current_user.id,
        ExtractedFinancialMetric.company_id == target.id,
    )
    if period_type in {"annual", "quarterly"}:
        q = q.filter(ExtractedFinancialMetric.period_type == period_type)

    rows = q.all()
    by_p: Dict[str, Dict[str, float]] = {}
    for m in rows:
        if m.normalized_millions is not None:
            by_p.setdefault(m.period_label, {})[m.metric_key] = m.normalized_millions

    ordered_periods = sorted(by_p.keys(), key=_period_sort_key)
    series = []
    for idx, p_lbl in enumerate(ordered_periods):
        pm = by_p[p_lbl]
        prev = by_p[ordered_periods[idx - 1]] if idx > 0 else {}
        rev = pm.get("revenue")
        prev_rev = prev.get("revenue")
        rev_growth = round(((rev - prev_rev) / abs(prev_rev)) * 100.0, 2) if (rev is not None and prev_rev and prev_rev != 0) else None
        np_val = pm.get("net_profit")
        prev_np = prev.get("net_profit")
        np_growth = round(((np_val - prev_np) / abs(prev_np)) * 100.0, 2) if (np_val is not None and prev_np and prev_np != 0) else None
        op_inc = pm.get("operating_income")
        op_margin = round((op_inc / rev) * 100.0, 2) if (op_inc is not None and rev and rev != 0) else None
        np_margin = round((np_val / rev) * 100.0, 2) if (np_val is not None and rev and rev != 0) else None

        series.append({
            "period": p_lbl,
            "revenue": rev,
            "net_profit": np_val,
            "gross_profit": pm.get("gross_profit"),
            "total_debt": pm.get("total_debt"),
            "shareholders_equity": pm.get("shareholders_equity"),
            "total_assets": pm.get("total_assets"),
            "operating_cash_flow": pm.get("operating_cash_flow"),
            "free_cash_flow": pm.get("free_cash_flow"),
            "revenue_growth_pct": rev_growth,
            "net_profit_growth_pct": np_growth,
            "operating_margin_pct": op_margin,
            "net_profit_margin_pct": np_margin,
        })

    # Grounded AI trend explanations based strictly on observed series values
    explanations: List[str] = []
    if len(series) >= 2:
        prev_s, curr_s = series[-2], series[-1]
        if curr_s["revenue"] is not None and prev_s["revenue"] is not None:
            if curr_s["revenue"] > prev_s["revenue"] and curr_s["net_profit"] is not None and prev_s["net_profit"] is not None:
                if curr_s["net_profit"] < prev_s["net_profit"]:
                    explanations.append(
                        f"Revenue increased from {prev_s['revenue']:,.2f}M ({prev_s['period']}) to {curr_s['revenue']:,.2f}M ({curr_s['period']}), "
                        f"while Net Profit declined from {prev_s['net_profit']:,.2f}M to {curr_s['net_profit']:,.2f}M. "
                        "This indicates profitability did not improve at the same rate as sales."
                    )
                else:
                    explanations.append(
                        f"Revenue expanded {curr_s['revenue_growth_pct']:+.2f}% to {curr_s['revenue']:,.2f}M in {curr_s['period']} alongside "
                        f"Net Profit growth of {curr_s['net_profit_growth_pct']:+.2f}% to {curr_s['net_profit']:,.2f}M."
                    )
        if curr_s["total_debt"] is not None and prev_s["total_debt"] is not None:
            debt_delta = ((curr_s["total_debt"] - prev_s["total_debt"]) / abs(prev_s["total_debt"])) * 100.0 if prev_s["total_debt"] else 0.0
            explanations.append(
                f"Total Debt moved {debt_delta:+.2f}% from {prev_s['total_debt']:,.2f}M ({prev_s['period']}) to {curr_s['total_debt']:,.2f}M ({curr_s['period']})."
            )
        if curr_s["operating_cash_flow"] is not None and prev_s["operating_cash_flow"] is not None:
            explanations.append(
                f"Operating Cash Flow shifted from {prev_s['operating_cash_flow']:,.2f}M ({prev_s['period']}) to {curr_s['operating_cash_flow']:,.2f}M ({curr_s['period']})."
            )
    elif len(series) == 1:
        explanations.append("Only one reporting period is available. Upload an additional period to compute multi-period growth trends.")

    return {
        "company": {"id": target.id, "name": target.name, "currency": target.default_currency},
        "series": series,
        "explanations": explanations,
    }


@router.get("/anomalies")
def list_anomalies(
    company_id: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    review_status: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(FinancialAnomaly, Company)
        .join(Company, Company.id == FinancialAnomaly.company_id)
        .filter(FinancialAnomaly.owner_id == current_user.id)
    )
    if company_id:
        q = q.filter(FinancialAnomaly.company_id == company_id)
    if severity and severity != "all":
        q = q.filter(FinancialAnomaly.severity == severity)
    if review_status and review_status != "all":
        q = q.filter(FinancialAnomaly.review_status == review_status)

    rows = q.order_by(FinancialAnomaly.created_at.desc()).all()
    return {
        "items": [
            {
                "id": a.id,
                "company_id": a.company_id,
                "company_name": comp.name,
                "currency": comp.default_currency,
                "title": a.title,
                "period_label": a.period_label,
                "metric_key": a.metric_key,
                "metric_name": a.metric_name,
                "actual_value": a.actual_value,
                "previous_value": a.previous_value,
                "percentage_change": a.percentage_change,
                "z_score": a.z_score,
                "detection_method": a.detection_method,
                "severity": a.severity,
                "explanation": a.explanation,
                "supporting_source": a.supporting_source or {},
                "review_status": a.review_status,
                "reviewer_notes": a.reviewer_notes,
                "dismiss_reason": a.dismiss_reason,
                "created_at": a.created_at,
            }
            for a, comp in rows
        ]
    }


@router.patch("/anomalies/{anomaly_id}")
def review_anomaly(
    anomaly_id: str,
    payload: AnomalyReviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    anomaly = (
        db.query(FinancialAnomaly)
        .filter(FinancialAnomaly.id == anomaly_id, FinancialAnomaly.owner_id == current_user.id)
        .first()
    )
    if not anomaly:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Anomaly not found.")

    anomaly.review_status = payload.review_status
    if payload.reviewer_notes is not None:
        anomaly.reviewer_notes = payload.reviewer_notes
    if payload.dismiss_reason is not None:
        anomaly.dismiss_reason = payload.dismiss_reason
    anomaly.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(anomaly)
    return {"id": anomaly.id, "review_status": anomaly.review_status, "reviewer_notes": anomaly.reviewer_notes}


@router.get("/anomalies/export")
def export_anomalies_csv(
    company_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(FinancialAnomaly, Company)
        .join(Company, Company.id == FinancialAnomaly.company_id)
        .filter(FinancialAnomaly.owner_id == current_user.id)
    )
    if company_id:
        q = q.filter(FinancialAnomaly.company_id == company_id)
    rows = q.all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Company", "Period", "Title", "Metric", "Actual (M)", "Previous (M)",
        "% Change", "Z-Score", "Method", "Severity", "Review Status", "Explanation", "Notes",
    ])
    for a, comp in rows:
        writer.writerow([
            comp.name, a.period_label, a.title, a.metric_name, a.actual_value, a.previous_value,
            a.percentage_change, a.z_score, a.detection_method, a.severity, a.review_status,
            a.explanation, a.reviewer_notes or "",
        ])

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=finsight_anomalies_report.csv"},
    )
