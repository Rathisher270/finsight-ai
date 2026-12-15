from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.rate_limit import rate_limit_dependency
from app.database.session import get_db
from app.models.entities import Company, ExtractedFinancialMetric, FinancialRatio, User
from app.services.analysis_pipeline import _period_sort_key

router = APIRouter(prefix="/api/companies", tags=["Company Comparison"], dependencies=[Depends(rate_limit_dependency)])


class CompareCompaniesRequest(BaseModel):
    company_ids: List[str] = Field(..., min_length=2, max_length=6)
    period_label: Optional[str] = None
    target_currency: Optional[str] = None
    fx_rates: Optional[Dict[str, float]] = None  # e.g. {"INR_TO_USD": 0.012}


@router.post("/compare")
def compare_companies(
    payload: CompareCompaniesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    companies = (
        db.query(Company)
        .filter(Company.owner_id == current_user.id, Company.id.in_(payload.company_ids))
        .all()
    )
    if len(companies) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please select at least two valid companies from your workspace.",
        )

    warnings: List[str] = []
    currencies = {c.default_currency for c in companies}
    fx_map = payload.fx_rates or {}
    if len(currencies) > 1 and not payload.target_currency:
        warnings.append(
            f"Companies report in different currencies ({', '.join(sorted(currencies))}). "
            "Monetary figures are displayed in each company's native reporting currency because no verified FX conversion rate was applied."
        )

    rows = []
    selected_periods_used = set()

    for comp in companies:
        m_rows = (
            db.query(ExtractedFinancialMetric)
            .filter(ExtractedFinancialMetric.owner_id == current_user.id, ExtractedFinancialMetric.company_id == comp.id)
            .all()
        )
        r_rows = (
            db.query(FinancialRatio)
            .filter(FinancialRatio.owner_id == current_user.id, FinancialRatio.company_id == comp.id)
            .all()
        )
        periods = sorted({m.period_label for m in m_rows}, key=_period_sort_key)
        active_period = payload.period_label if (payload.period_label and payload.period_label in periods) else (periods[-1] if periods else None)
        if active_period:
            selected_periods_used.add(active_period)
        prev_period = None
        if active_period and active_period in periods:
            idx = periods.index(active_period)
            if idx > 0:
                prev_period = periods[idx - 1]

        curr_m = {m.metric_key: m.normalized_millions for m in m_rows if m.period_label == active_period and m.normalized_millions is not None}
        prev_m = {m.metric_key: m.normalized_millions for m in m_rows if m.period_label == prev_period and m.normalized_millions is not None} if prev_period else {}
        curr_r = {r.ratio_key: r.value for r in r_rows if r.period_label == active_period and r.status == "calculated"}

        # Optional FX conversion ONLY if reliable FX rate explicitly provided
        fx_mult = 1.0
        display_currency = comp.default_currency
        if payload.target_currency and payload.target_currency.upper() != comp.default_currency:
            rate_key = f"{comp.default_currency}_TO_{payload.target_currency.upper()}"
            if rate_key in fx_map and fx_map[rate_key] > 0:
                fx_mult = fx_map[rate_key]
                display_currency = payload.target_currency.upper()
            else:
                warnings.append(
                    f"Missing FX rate '{rate_key}' for {comp.name}; kept in native currency {comp.default_currency}."
                )

        def conv(val: Optional[float]) -> Optional[float]:
            return round(val * fx_mult, 2) if val is not None else None

        rev = curr_m.get("revenue")
        prev_rev = prev_m.get("revenue")
        rev_growth = round(((rev - prev_rev) / abs(prev_rev)) * 100.0, 2) if (rev is not None and prev_rev and prev_rev != 0) else None

        metrics_dict = {
            "revenue": conv(rev),
            "revenue_growth_pct": rev_growth,
            "net_profit": conv(curr_m.get("net_profit")),
            "net_profit_margin_pct": curr_r.get("net_profit_margin"),
            "gross_profit_margin_pct": curr_r.get("gross_profit_margin"),
            "roe_pct": curr_r.get("return_on_equity"),
            "roa_pct": curr_r.get("return_on_assets"),
            "current_ratio": curr_r.get("current_ratio"),
            "debt_to_equity": curr_r.get("debt_to_equity"),
            "operating_cash_flow": conv(curr_m.get("operating_cash_flow")),
            "free_cash_flow": conv(curr_m.get("free_cash_flow")),
        }

        available_count = sum(1 for v in metrics_dict.values() if v is not None)
        rows.append({
            "company_id": comp.id,
            "company_name": comp.name,
            "ticker": comp.ticker,
            "sector": comp.sector,
            "period_label": active_period or "Unavailable",
            "currency": display_currency,
            "data_availability_pct": round((available_count / len(metrics_dict)) * 100.0, 1),
            "metrics": metrics_dict,
        })

    if len(selected_periods_used) > 1:
        warnings.append(
            f"Selected companies are showing different reporting periods ({', '.join(sorted(selected_periods_used))}). "
            "Interpret comparisons cautiously across mismatched fiscal periods."
        )

    # Data-grounded AI comparison summary
    highlights: List[str] = []
    valid_npm = [r for r in rows if r["metrics"]["net_profit_margin_pct"] is not None]
    if len(valid_npm) >= 2:
        best_npm = max(valid_npm, key=lambda r: r["metrics"]["net_profit_margin_pct"])
        highlights.append(
            f"Highest Net Profit Margin: {best_npm['company_name']} at {best_npm['metrics']['net_profit_margin_pct']:.2f}% ({best_npm['period_label']})."
        )
    valid_dte = [r for r in rows if r["metrics"]["debt_to_equity"] is not None]
    if len(valid_dte) >= 2:
        low_dte = min(valid_dte, key=lambda r: r["metrics"]["debt_to_equity"])
        highlights.append(
            f"Lowest Debt-to-Equity leverage: {low_dte['company_name']} at {low_dte['metrics']['debt_to_equity']:.2f}x."
        )
    valid_roe = [r for r in rows if r["metrics"]["roe_pct"] is not None]
    if len(valid_roe) >= 2:
        best_roe = max(valid_roe, key=lambda r: r["metrics"]["roe_pct"])
        highlights.append(
            f"Strongest Return on Equity: {best_roe['company_name']} at {best_roe['metrics']['roe_pct']:.2f}%."
        )

    return {
        "companies": rows,
        "warnings": warnings,
        "highlights": highlights,
    }
