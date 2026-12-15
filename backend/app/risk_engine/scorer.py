from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


RISK_METHODOLOGY_DISCLAIMER = (
    "FinSight AI risk indicators are heuristic analytical signals derived from documented thresholds "
    "and extracted financial statements. They are NOT credit ratings, audit opinions, or investment advice."
)


@dataclass
class RiskCategoryOutput:
    risk_category: str  # liquidity | debt | profitability | cash_flow | revenue_stability | financial_reporting
    risk_level: str  # low | medium | high | critical | insufficient_data
    score: Optional[float]  # 0 (lowest risk) to 100 (highest risk)
    indicators: List[str]
    supporting_metrics: Dict[str, Any]
    threshold_rules: Dict[str, str]
    explanation: str
    source_references: List[Dict[str, Any]] = field(default_factory=list)


def evaluate_company_risks(
    period_label: str,
    metrics: Dict[str, float],
    ratios: Dict[str, Optional[float]],
    prior_metrics: Optional[Dict[str, float]] = None,
    failed_pages_count: int = 0,
    low_confidence_metrics_count: int = 0,
    sources: Optional[Dict[str, Dict[str, Any]]] = None,
) -> List[RiskCategoryOutput]:
    prior = prior_metrics or {}
    src_map = sources or {}
    outputs: List[RiskCategoryOutput] = []

    def refs(keys: List[str]) -> List[Dict[str, Any]]:
        return [src_map[k] for k in keys if k in src_map and src_map[k]]

    # A. Liquidity Risk
    curr_ratio = ratios.get("current_ratio")
    quick_ratio = ratios.get("quick_ratio")
    cash_ratio = ratios.get("cash_ratio")
    liq_rules = {
        "high": "Current Ratio < 1.0x or Quick Ratio < 0.75x",
        "medium": "Current Ratio between 1.0x and 1.4x",
        "low": "Current Ratio >= 1.4x and Quick Ratio >= 1.0x",
    }
    if curr_ratio is None:
        outputs.append(RiskCategoryOutput(
            risk_category="liquidity",
            risk_level="insufficient_data",
            score=None,
            indicators=["Current Ratio could not be calculated due to missing Current Assets or Current Liabilities."],
            supporting_metrics={},
            threshold_rules=liq_rules,
            explanation="Insufficient short-term balance sheet figures to evaluate liquidity risk.",
            source_references=refs(["current_assets", "current_liabilities"]),
        ))
    else:
        indicators = [f"Current Ratio: {curr_ratio:.2f}x"]
        if quick_ratio is not None:
            indicators.append(f"Quick Ratio: {quick_ratio:.2f}x")
        if cash_ratio is not None:
            indicators.append(f"Cash Ratio: {cash_ratio:.2f}x")

        if curr_ratio < 0.8 or (quick_ratio is not None and quick_ratio < 0.5):
            level, score = "critical", 85.0
        elif curr_ratio < 1.0 or (quick_ratio is not None and quick_ratio < 0.75):
            level, score = "high", 70.0
        elif curr_ratio < 1.4:
            level, score = "medium", 45.0
        else:
            level, score = "low", 20.0

        outputs.append(RiskCategoryOutput(
            risk_category="liquidity",
            risk_level=level,
            score=score,
            indicators=indicators,
            supporting_metrics={"current_ratio": curr_ratio, "quick_ratio": quick_ratio, "cash_ratio": cash_ratio},
            threshold_rules=liq_rules,
            explanation=f"Assigned {level.upper()} liquidity risk because Current Ratio is {curr_ratio:.2f}x"
                        + (f" and Quick Ratio is {quick_ratio:.2f}x." if quick_ratio is not None else "."),
            source_references=refs(["current_assets", "current_liabilities", "cash_and_equivalents"]),
        ))

    # B. Debt / Solvency Risk
    dte = ratios.get("debt_to_equity")
    int_cov = ratios.get("interest_coverage")
    debt_rules = {
        "critical": "Negative Shareholders' Equity or Debt-to-Equity > 3.0x",
        "high": "Debt-to-Equity > 2.0x or Interest Coverage < 2.0x",
        "medium": "Debt-to-Equity between 1.0x and 2.0x",
        "low": "Debt-to-Equity <= 1.0x and healthy coverage",
    }
    equity = metrics.get("shareholders_equity")
    if dte is None and equity is None:
        outputs.append(RiskCategoryOutput(
            risk_category="debt",
            risk_level="insufficient_data",
            score=None,
            indicators=["Debt-to-Equity unavailable due to missing Total Debt or Shareholders' Equity."],
            supporting_metrics={},
            threshold_rules=debt_rules,
            explanation="Insufficient leverage figures to score debt risk.",
            source_references=refs(["total_debt", "shareholders_equity"]),
        ))
    else:
        indicators = []
        if dte is not None:
            indicators.append(f"Debt-to-Equity: {dte:.2f}x")
        if int_cov is not None:
            indicators.append(f"Interest Coverage: {int_cov:.2f}x")
        if equity is not None and equity <= 0:
            level, score = "critical", 90.0
            indicators.append("Shareholders' Equity is zero or negative.")
        elif (dte is not None and dte > 3.0) or (int_cov is not None and int_cov < 1.2):
            level, score = "critical", 82.0
        elif (dte is not None and dte > 2.0) or (int_cov is not None and int_cov < 2.0):
            level, score = "high", 68.0
        elif dte is not None and dte > 1.0:
            level, score = "medium", 45.0
        else:
            level, score = "low", 22.0

        outputs.append(RiskCategoryOutput(
            risk_category="debt",
            risk_level=level,
            score=score,
            indicators=indicators,
            supporting_metrics={"debt_to_equity": dte, "interest_coverage": int_cov, "total_debt": metrics.get("total_debt")},
            threshold_rules=debt_rules,
            explanation=f"Assigned {level.upper()} debt risk based on leverage ({dte if dte is not None else 'N/A'}x D/E)"
                        + (f" and interest coverage ({int_cov:.2f}x)." if int_cov is not None else "."),
            source_references=refs(["total_debt", "shareholders_equity", "interest_expense"]),
        ))

    # C. Profitability Risk
    npm = ratios.get("net_profit_margin")
    opm = ratios.get("operating_profit_margin")
    prof_rules = {
        "high": "Net Profit Margin < 0% (net loss) or Operating Margin < 3%",
        "medium": "Net Profit Margin between 0% and 7%",
        "low": "Net Profit Margin >= 7%",
    }
    if npm is None and opm is None:
        outputs.append(RiskCategoryOutput(
            risk_category="profitability",
            risk_level="insufficient_data",
            score=None,
            indicators=["Profit margin ratios unavailable."],
            supporting_metrics={},
            threshold_rules=prof_rules,
            explanation="Insufficient revenue or profit figures to evaluate profitability risk.",
            source_references=refs(["revenue", "net_profit"]),
        ))
    else:
        primary = npm if npm is not None else opm
        indicators = []
        if npm is not None:
            indicators.append(f"Net Profit Margin: {npm:.2f}%")
        if opm is not None:
            indicators.append(f"Operating Margin: {opm:.2f}%")

        if primary < -5.0:
            level, score = "critical", 84.0
        elif primary < 0.0 or (opm is not None and opm < 3.0):
            level, score = "high", 68.0
        elif primary < 7.0:
            level, score = "medium", 42.0
        else:
            level, score = "low", 18.0

        outputs.append(RiskCategoryOutput(
            risk_category="profitability",
            risk_level=level,
            score=score,
            indicators=indicators,
            supporting_metrics={"net_profit_margin": npm, "operating_profit_margin": opm},
            threshold_rules=prof_rules,
            explanation=f"Assigned {level.upper()} profitability risk with Net Profit Margin at {npm if npm is not None else 'N/A'}%.",
            source_references=refs(["revenue", "operating_income", "net_profit"]),
        ))

    # D. Cash Flow Risk
    ocf = metrics.get("operating_cash_flow")
    fcf = metrics.get("free_cash_flow")
    if fcf is None and ocf is not None and "capital_expenditure" in metrics:
        fcf = ocf - abs(metrics["capital_expenditure"])
    np_val = metrics.get("net_profit")
    cf_rules = {
        "critical": "Negative Operating Cash Flow",
        "high": "Negative Free Cash Flow or OCF < 50% of Net Profit",
        "medium": "OCF between 50% and 80% of Net Profit",
        "low": "Positive OCF & FCF with OCF >= 80% of Net Profit",
    }
    if ocf is None:
        outputs.append(RiskCategoryOutput(
            risk_category="cash_flow",
            risk_level="insufficient_data",
            score=None,
            indicators=["Operating Cash Flow unavailable."],
            supporting_metrics={},
            threshold_rules=cf_rules,
            explanation="Cash flow statement figures were not available for this period.",
            source_references=refs(["operating_cash_flow"]),
        ))
    else:
        indicators = [f"Operating Cash Flow: {ocf:,.2f}M"]
        if fcf is not None:
            indicators.append(f"Free Cash Flow: {fcf:,.2f}M")
        ocf_to_np = (ocf / np_val) if (np_val and np_val > 0) else None
        if ocf_to_np is not None:
            indicators.append(f"OCF / Net Profit Conversion: {ocf_to_np * 100:.1f}%")

        if ocf < 0:
            level, score = "critical", 86.0
        elif (fcf is not None and fcf < 0) or (ocf_to_np is not None and ocf_to_np < 0.5):
            level, score = "high", 66.0
        elif ocf_to_np is not None and ocf_to_np < 0.8:
            level, score = "medium", 44.0
        else:
            level, score = "low", 18.0

        outputs.append(RiskCategoryOutput(
            risk_category="cash_flow",
            risk_level=level,
            score=score,
            indicators=indicators,
            supporting_metrics={"operating_cash_flow": ocf, "free_cash_flow": fcf, "ocf_to_net_profit": ocf_to_np},
            threshold_rules=cf_rules,
            explanation=f"Assigned {level.upper()} cash flow risk based on OCF ({ocf:,.2f}M) and FCF ({fcf if fcf is not None else 'N/A'}M).",
            source_references=refs(["operating_cash_flow", "free_cash_flow", "capital_expenditure"]),
        ))

    # E. Revenue Stability Risk
    rev = metrics.get("revenue")
    prev_rev = prior.get("revenue")
    rev_rules = {
        "high": "YoY Revenue decline >= 15%",
        "medium": "YoY Revenue decline between 0% and 15%",
        "low": "Positive YoY Revenue growth",
    }
    if rev is None or prev_rev is None or prev_rev == 0:
        outputs.append(RiskCategoryOutput(
            risk_category="revenue_stability",
            risk_level="insufficient_data",
            score=None,
            indicators=["Requires at least two reporting periods of Revenue to assess stability."],
            supporting_metrics={"revenue": rev},
            threshold_rules=rev_rules,
            explanation="Prior-period revenue unavailable for year-over-year comparison.",
            source_references=refs(["revenue"]),
        ))
    else:
        yoy = ((rev - prev_rev) / abs(prev_rev)) * 100.0
        indicators = [f"YoY Revenue Change: {yoy:+.2f}%", f"Current Revenue: {rev:,.2f}M", f"Prior Revenue: {prev_rev:,.2f}M"]
        if yoy <= -15.0:
            level, score = "high", 72.0
        elif yoy < 0.0:
            level, score = "medium", 48.0
        else:
            level, score = "low", 16.0

        outputs.append(RiskCategoryOutput(
            risk_category="revenue_stability",
            risk_level=level,
            score=score,
            indicators=indicators,
            supporting_metrics={"revenue": rev, "prior_revenue": prev_rev, "yoy_growth_pct": round(yoy, 2)},
            threshold_rules=rev_rules,
            explanation=f"Assigned {level.upper()} revenue stability risk with YoY revenue change of {yoy:+.2f}%.",
            source_references=refs(["revenue"]),
        ))

    # F. Financial Reporting Risk (Data Quality & Accrual Divergence)
    rep_rules = {
        "high": "Failed document pages > 0 or > 30% low-confidence extractions or severe accrual divergence",
        "medium": "Any low-confidence extractions requiring verification",
        "low": "Clean document extraction and consistent cash-earnings alignment",
    }
    indicators = [
        f"Failed Document Pages: {failed_pages_count}",
        f"Low-Confidence Metrics (<0.75): {low_confidence_metrics_count}",
    ]
    accrual_gap = (
        np_val is not None and ocf is not None and np_val > 0 and ocf < 0
    )
    if accrual_gap:
        indicators.append("Positive Net Profit paired with negative Operating Cash Flow.")

    if failed_pages_count > 0 or accrual_gap or low_confidence_metrics_count >= 5:
        level, score = "high", 68.0
    elif low_confidence_metrics_count > 0:
        level, score = "medium", 40.0
    else:
        level, score = "low", 15.0

    outputs.append(RiskCategoryOutput(
        risk_category="financial_reporting",
        risk_level=level,
        score=score,
        indicators=indicators,
        supporting_metrics={
            "failed_pages_count": failed_pages_count,
            "low_confidence_metrics_count": low_confidence_metrics_count,
            "accrual_gap": accrual_gap,
        },
        threshold_rules=rep_rules,
        explanation=f"Assigned {level.upper()} reporting/data-quality risk based on extraction completeness and earnings-cash alignment.",
        source_references=refs(["net_profit", "operating_cash_flow"]),
    ))

    return outputs
