from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.rate_limit import rate_limit_dependency
from app.database.session import get_db
from app.models.entities import Company, RiskAssessment, User
from app.risk_engine.scorer import RISK_METHODOLOGY_DISCLAIMER
from app.services.analysis_pipeline import _period_sort_key

router = APIRouter(prefix="/api/risk", tags=["Risk Intelligence"], dependencies=[Depends(rate_limit_dependency)])


@router.get("/overview")
def get_risk_overview(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    companies = db.query(Company).filter(Company.owner_id == current_user.id).all()
    all_risks = db.query(RiskAssessment).filter(RiskAssessment.owner_id == current_user.id).all()

    by_comp: Dict[str, List[RiskAssessment]] = {}
    for rk in all_risks:
        by_comp.setdefault(rk.company_id, []).append(rk)

    company_summaries = []
    for comp in companies:
        c_risks = by_comp.get(comp.id, [])
        if not c_risks:
            continue
        periods = sorted({r.period_label for r in c_risks}, key=_period_sort_key)
        latest = periods[-1]
        latest_items = [r for r in c_risks if r.period_label == latest]
        numeric_scores = [r.score for r in latest_items if r.score is not None]
        avg_score = round(sum(numeric_scores) / len(numeric_scores), 1) if numeric_scores else None
        company_summaries.append({
            "company_id": comp.id,
            "company_name": comp.name,
            "latest_period": latest,
            "heuristic_risk_index": avg_score,
            "categories": [
                {
                    "risk_category": r.risk_category,
                    "risk_level": r.risk_level,
                    "score": r.score,
                    "explanation": r.explanation,
                }
                for r in latest_items
            ],
        })

    return {
        "disclaimer": RISK_METHODOLOGY_DISCLAIMER,
        "companies": company_summaries,
    }


@router.get("/{company_id}")
def get_company_risk(
    company_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    comp = db.query(Company).filter(Company.id == company_id, Company.owner_id == current_user.id).first()
    if not comp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")

    risks = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.owner_id == current_user.id, RiskAssessment.company_id == company_id)
        .all()
    )
    periods = sorted({r.period_label for r in risks}, key=_period_sort_key)
    latest = periods[-1] if periods else None

    trend: List[Dict[str, Any]] = []
    for p in periods:
        p_items = [r for r in risks if r.period_label == p]
        row: Dict[str, Any] = {"period": p}
        scores = []
        for item in p_items:
            row[item.risk_category] = item.score
            if item.score is not None:
                scores.append(item.score)
        row["overall_heuristic_index"] = round(sum(scores) / len(scores), 1) if scores else None
        trend.append(row)

    latest_assessments = [
        {
            "id": r.id,
            "period_label": r.period_label,
            "risk_category": r.risk_category,
            "risk_level": r.risk_level,
            "score": r.score,
            "indicators": r.indicators or [],
            "supporting_metrics": r.supporting_metrics or {},
            "threshold_rules": r.threshold_rules or {},
            "explanation": r.explanation,
            "source_references": r.source_references or [],
        }
        for r in risks if r.period_label == latest
    ]

    return {
        "company": {"id": comp.id, "name": comp.name, "currency": comp.default_currency},
        "latest_period": latest,
        "disclaimer": RISK_METHODOLOGY_DISCLAIMER,
        "assessments": latest_assessments,
        "trend": trend,
    }
