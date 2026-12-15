from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class MetricValueRef:
    key: str
    value: float
    currency: str
    period_label: str
    source_page: Optional[int] = None
    table_reference: Optional[str] = None
    document_id: Optional[str] = None
    document_name: Optional[str] = None


@dataclass
class CalculatedRatioResult:
    category: str
    ratio_key: str
    ratio_name: str
    value: Optional[float]
    unit: str  # % | x | ratio | currency
    formula: str
    inputs_used: Dict[str, Any]
    missing_inputs: List[str]
    calculation_notes: str
    simple_explanation: str
    professional_explanation: str
    source_references: List[Dict[str, Any]] = field(default_factory=list)
    status: str = "calculated"  # calculated | unavailable


def _refs_for(items: List[Optional[MetricValueRef]]) -> List[Dict[str, Any]]:
    refs = []
    seen = set()
    for it in items:
        if not it:
            continue
        sig = (it.document_id, it.source_page, it.table_reference, it.key)
        if sig in seen:
            continue
        seen.add(sig)
        refs.append({
            "metric": it.key,
            "period": it.period_label,
            "document_id": it.document_id,
            "document_name": it.document_name,
            "page": it.source_page,
            "table": it.table_reference,
        })
    return refs


def _safe_avg(
    current: Optional[MetricValueRef],
    previous: Optional[MetricValueRef],
    label: str,
) -> Tuple[Optional[float], str, List[Optional[MetricValueRef]]]:
    if current is None:
        return None, f"{label} unavailable.", []
    if previous is not None and previous.currency == current.currency:
        avg_val = (current.value + previous.value) / 2.0
        return (
            avg_val,
            f"Used average {label} from opening ({previous.period_label}: {previous.value:,.2f}) and closing ({current.period_label}: {current.value:,.2f}) balances.",
            [current, previous],
        )
    return (
        current.value,
        f"Used closing {label} ({current.period_label}) only because opening/prior period balance was unavailable.",
        [current],
    )


def compute_ratios_for_period(
    current_metrics: Dict[str, MetricValueRef],
    previous_metrics: Optional[Dict[str, MetricValueRef]] = None,
    market_price: Optional[float] = None,
    market_price_source: Optional[str] = None,
    shares_outstanding: Optional[float] = None,
) -> List[CalculatedRatioResult]:
    prev = previous_metrics or {}
    results: List[CalculatedRatioResult] = []

    def get(k: str) -> Optional[MetricValueRef]:
        return current_metrics.get(k)

    def get_prev(k: str) -> Optional[MetricValueRef]:
        return prev.get(k)

    def add_ratio(
        category: str,
        ratio_key: str,
        ratio_name: str,
        formula: str,
        unit: str,
        simple_desc: str,
        prof_desc: str,
        numerator: Optional[MetricValueRef],
        denominator_val: Optional[float],
        denominator_label: str,
        required_missing: List[str],
        notes: str = "",
        scale_pct: bool = False,
        extra_inputs: Optional[Dict[str, Any]] = None,
        ref_list: Optional[List[Optional[MetricValueRef]]] = None,
    ):
        inputs_used = dict(extra_inputs or {})
        if numerator is not None:
            inputs_used[numerator.key] = numerator.value
        if denominator_val is not None:
            inputs_used[denominator_label] = denominator_val

        if required_missing or numerator is None or denominator_val is None or denominator_val == 0:
            missing = list(required_missing)
            if denominator_val == 0 and not missing:
                notes_final = (notes + " Denominator is zero; ratio cannot be computed.").strip()
            else:
                notes_final = (notes + " Missing required underlying financial figures.").strip()
            results.append(
                CalculatedRatioResult(
                    category=category,
                    ratio_key=ratio_key,
                    ratio_name=ratio_name,
                    value=None,
                    unit=unit,
                    formula=formula,
                    inputs_used=inputs_used,
                    missing_inputs=missing,
                    calculation_notes=notes_final,
                    simple_explanation=simple_desc,
                    professional_explanation=prof_desc,
                    source_references=_refs_for(ref_list or [numerator]),
                    status="unavailable",
                )
            )
            return

        val = (numerator.value / denominator_val) * (100.0 if scale_pct else 1.0)
        results.append(
            CalculatedRatioResult(
                category=category,
                ratio_key=ratio_key,
                ratio_name=ratio_name,
                value=round(val, 2),
                unit=unit,
                formula=formula,
                inputs_used=inputs_used,
                missing_inputs=[],
                calculation_notes=notes or "Calculated directly from extracted statement figures.",
                simple_explanation=simple_desc,
                professional_explanation=prof_desc,
                source_references=_refs_for(ref_list or [numerator]),
                status="calculated",
            )
        )

    rev = get("revenue")
    cogs = get("cogs")
    gp = get("gross_profit")
    # Derive gross_profit only when both revenue and cogs exist and gross_profit wasn't explicitly reported
    derived_gp = gp
    gp_note = ""
    if derived_gp is None and rev is not None and cogs is not None and rev.currency == cogs.currency:
        derived_gp = MetricValueRef(
            key="gross_profit_derived",
            value=rev.value - cogs.value,
            currency=rev.currency,
            period_label=rev.period_label,
            source_page=rev.source_page,
            table_reference=rev.table_reference,
            document_id=rev.document_id,
            document_name=rev.document_name,
        )
        gp_note = "Gross Profit derived as Revenue minus Cost of Goods Sold."

    op_inc = get("operating_income")
    net_prof = get("net_profit")
    tot_assets = get("total_assets")
    curr_assets = get("current_assets")
    curr_liab = get("current_liabilities")
    inv = get("inventory")
    ar = get("accounts_receivable")
    cash = get("cash_and_equivalents")
    equity = get("shareholders_equity")
    tot_debt = get("total_debt")
    tot_liab = get("total_liabilities")
    int_exp = get("interest_expense")
    eps = get("eps")

    # 1. PROFITABILITY RATIOS
    add_ratio(
        "profitability",
        "gross_profit_margin",
        "Gross Profit Margin",
        "(Gross Profit / Revenue) × 100",
        "%",
        "Shows how much money the company keeps from sales after paying direct production costs.",
        "Measures core production efficiency and pricing power before operating overhead, expressed as percentage of revenue.",
        derived_gp,
        rev.value if rev else None,
        "revenue",
        [k for k, v in [("gross_profit", derived_gp), ("revenue", rev)] if v is None],
        notes=gp_note,
        scale_pct=True,
        ref_list=[derived_gp, rev, cogs],
    )

    add_ratio(
        "profitability",
        "operating_profit_margin",
        "Operating Profit Margin",
        "(Operating Income / Revenue) × 100",
        "%",
        "Shows the share of sales left after paying both direct costs and day-to-day operating expenses.",
        "Evaluates operating efficiency (EBIT margin) independent of capital structure and tax jurisdiction.",
        op_inc,
        rev.value if rev else None,
        "revenue",
        [k for k, v in [("operating_income", op_inc), ("revenue", rev)] if v is None],
        scale_pct=True,
        ref_list=[op_inc, rev],
    )

    add_ratio(
        "profitability",
        "net_profit_margin",
        "Net Profit Margin",
        "(Net Profit / Revenue) × 100",
        "%",
        "Shows the final profit earned for every 100 units of revenue after all expenses and taxes.",
        "Measures bottom-line profitability relative to top-line revenue after interest, taxes, and non-operating items.",
        net_prof,
        rev.value if rev else None,
        "revenue",
        [k for k, v in [("net_profit", net_prof), ("revenue", rev)] if v is None],
        scale_pct=True,
        ref_list=[net_prof, rev],
    )

    avg_assets_val, avg_assets_note, avg_assets_refs = _safe_avg(tot_assets, get_prev("total_assets"), "Total Assets")
    add_ratio(
        "profitability",
        "return_on_assets",
        "Return on Assets (ROA)",
        "(Net Profit / Average Total Assets) × 100",
        "%",
        "Shows how effectively the company turns its total assets into profit.",
        "Measures capital efficiency across the entire asset base; uses opening/closing average assets when prior period is available.",
        net_prof,
        avg_assets_val,
        "average_total_assets",
        [k for k, v in [("net_profit", net_prof), ("total_assets", tot_assets)] if v is None],
        notes=avg_assets_note,
        scale_pct=True,
        ref_list=[net_prof] + avg_assets_refs,
    )

    avg_eq_val, avg_eq_note, avg_eq_refs = _safe_avg(equity, get_prev("shareholders_equity"), "Shareholders' Equity")
    add_ratio(
        "profitability",
        "return_on_equity",
        "Return on Equity (ROE)",
        "(Net Profit / Average Shareholders' Equity) × 100",
        "%",
        "Shows how much profit the company generates for each unit of money invested by shareholders.",
        "Measures return generated on book equity; sensitive to financial leverage and uses average equity when opening balance exists.",
        net_prof,
        avg_eq_val,
        "average_shareholders_equity",
        [k for k, v in [("net_profit", net_prof), ("shareholders_equity", equity)] if v is None],
        notes=avg_eq_note,
        scale_pct=True,
        ref_list=[net_prof] + avg_eq_refs,
    )

    # 2. LIQUIDITY RATIOS
    add_ratio(
        "liquidity",
        "current_ratio",
        "Current Ratio",
        "Current Assets / Current Liabilities",
        "x",
        "Checks if the company has enough short-term assets to pay bills due within the next year.",
        "Measures short-term liquidity buffer covering current obligations; values below 1.0x may signal tighter working capital.",
        curr_assets,
        curr_liab.value if curr_liab else None,
        "current_liabilities",
        [k for k, v in [("current_assets", curr_assets), ("current_liabilities", curr_liab)] if v is None],
        ref_list=[curr_assets, curr_liab],
    )

    # Quick Ratio: (Current Assets - Inventory) / Current Liabilities OR (Cash + AR) / Current Liabilities
    quick_num: Optional[MetricValueRef] = None
    quick_note = ""
    quick_missing: List[str] = []
    if curr_assets is not None and inv is not None and curr_assets.currency == inv.currency:
        quick_num = MetricValueRef(
            key="quick_assets",
            value=curr_assets.value - inv.value,
            currency=curr_assets.currency,
            period_label=curr_assets.period_label,
            source_page=curr_assets.source_page,
            table_reference=curr_assets.table_reference,
            document_id=curr_assets.document_id,
            document_name=curr_assets.document_name,
        )
        quick_note = "Computed as (Current Assets - Inventory) / Current Liabilities."
    elif cash is not None and ar is not None and cash.currency == ar.currency:
        quick_num = MetricValueRef(
            key="quick_assets",
            value=cash.value + ar.value,
            currency=cash.currency,
            period_label=cash.period_label,
            source_page=cash.source_page,
            table_reference=cash.table_reference,
            document_id=cash.document_id,
            document_name=cash.document_name,
        )
        quick_note = "Inventory unavailable; used alternative method (Cash + Accounts Receivable) / Current Liabilities."
    else:
        if curr_assets is None:
            quick_missing.append("current_assets")
        if inv is None:
            quick_missing.append("inventory")
    if curr_liab is None:
        quick_missing.append("current_liabilities")

    add_ratio(
        "liquidity",
        "quick_ratio",
        "Quick Ratio",
        "(Current Assets - Inventory) / Current Liabilities",
        "x",
        "Tests short-term financial strength without relying on selling inventory.",
        "Acid-test liquidity metric excluding less-liquid inventory from current assets.",
        quick_num,
        curr_liab.value if curr_liab else None,
        "current_liabilities",
        quick_missing,
        notes=quick_note,
        ref_list=[curr_assets, inv, cash, ar, curr_liab],
    )

    add_ratio(
        "liquidity",
        "cash_ratio",
        "Cash Ratio",
        "Cash and Cash Equivalents / Current Liabilities",
        "x",
        "Shows whether immediate cash alone can cover short-term obligations.",
        "Most conservative liquidity measure comparing unrestricted cash & equivalents against current liabilities.",
        cash,
        curr_liab.value if curr_liab else None,
        "current_liabilities",
        [k for k, v in [("cash_and_equivalents", cash), ("current_liabilities", curr_liab)] if v is None],
        ref_list=[cash, curr_liab],
    )

    # 3. SOLVENCY RATIOS
    add_ratio(
        "solvency",
        "debt_to_equity",
        "Debt-to-Equity Ratio",
        "Total Debt / Shareholders' Equity",
        "x",
        "Compares borrowed money against owners' capital to show how heavily leveraged the company is.",
        "Measures capital structure leverage; higher multiples indicate greater reliance on debt financing relative to equity.",
        tot_debt,
        equity.value if equity else None,
        "shareholders_equity",
        [k for k, v in [("total_debt", tot_debt), ("shareholders_equity", equity)] if v is None],
        ref_list=[tot_debt, equity],
    )

    debt_numerator = tot_liab or tot_debt
    debt_ratio_note = ""
    if tot_liab is None and tot_debt is not None:
        debt_ratio_note = "Total Liabilities unavailable; disclosed alternative using Total Debt / Total Assets."
    add_ratio(
        "solvency",
        "debt_ratio",
        "Debt Ratio",
        "Total Liabilities / Total Assets",
        "x",
        "Shows the portion of total company assets funded by debt and liabilities.",
        "Indicates total balance sheet leverage; values above 0.6x-0.7x indicate substantial creditor claims on assets.",
        debt_numerator,
        tot_assets.value if tot_assets else None,
        "total_assets",
        [k for k, v in [("total_liabilities_or_debt", debt_numerator), ("total_assets", tot_assets)] if v is None],
        notes=debt_ratio_note,
        ref_list=[debt_numerator, tot_assets],
    )

    add_ratio(
        "solvency",
        "interest_coverage",
        "Interest Coverage Ratio",
        "Operating Income (EBIT) / Interest Expense",
        "x",
        "Shows how many times the company's operating profit can pay its interest bills.",
        "Evaluates debt-servicing headroom; coverage below 2.0x warrants closer inspection of refinancing and cash flows.",
        op_inc,
        abs(int_exp.value) if int_exp and int_exp.value != 0 else None,
        "interest_expense",
        [k for k, v in [("operating_income", op_inc), ("interest_expense", int_exp)] if v is None],
        ref_list=[op_inc, int_exp],
    )

    # 4. EFFICIENCY RATIOS
    add_ratio(
        "efficiency",
        "asset_turnover",
        "Asset Turnover Ratio",
        "Revenue / Average Total Assets",
        "x",
        "Measures how much sales revenue the company generates from each unit of assets.",
        "Assesses asset utilization efficiency; compares top-line revenue against average total assets.",
        rev,
        avg_assets_val,
        "average_total_assets",
        [k for k, v in [("revenue", rev), ("total_assets", tot_assets)] if v is None],
        notes=avg_assets_note,
        ref_list=[rev] + avg_assets_refs,
    )

    avg_inv_val, avg_inv_note, avg_inv_refs = _safe_avg(inv, get_prev("inventory"), "Inventory")
    add_ratio(
        "efficiency",
        "inventory_turnover",
        "Inventory Turnover Ratio",
        "Cost of Goods Sold / Average Inventory",
        "x",
        "Shows how many times inventory is sold and replaced during the period.",
        "Measures inventory management speed; low turnover may reflect slow-moving stock or working capital tie-up.",
        cogs,
        avg_inv_val,
        "average_inventory",
        [k for k, v in [("cogs", cogs), ("inventory", inv)] if v is None],
        notes=avg_inv_note,
        ref_list=[cogs] + avg_inv_refs,
    )

    avg_ar_val, avg_ar_note, avg_ar_refs = _safe_avg(ar, get_prev("accounts_receivable"), "Accounts Receivable")
    add_ratio(
        "efficiency",
        "receivables_turnover",
        "Receivables Turnover Ratio",
        "Revenue / Average Accounts Receivable",
        "x",
        "Shows how quickly the company collects cash from customers who bought on credit.",
        "Measures credit collection efficiency; higher turnover corresponds to shorter Days Sales Outstanding (DSO).",
        rev,
        avg_ar_val,
        "average_accounts_receivable",
        [k for k, v in [("revenue", rev), ("accounts_receivable", ar)] if v is None],
        notes=avg_ar_note,
        ref_list=[rev] + avg_ar_refs,
    )

    # 5. VALUATION RATIOS
    results.append(
        CalculatedRatioResult(
            category="valuation",
            ratio_key="earnings_per_share",
            ratio_name="Earnings Per Share (EPS)",
            value=round(eps.value, 2) if eps is not None else None,
            unit=eps.currency if eps else "currency",
            formula="Reported Diluted / Basic EPS (or Net Profit / Weighted Shares)",
            inputs_used={"eps": eps.value} if eps else {},
            missing_inputs=[] if eps else ["eps"],
            calculation_notes="Directly reported Earnings Per Share." if eps else "EPS was not present in extracted statements.",
            simple_explanation="The portion of a company's profit allocated to each individual share of stock.",
            professional_explanation="Per-share earnings profitability baseline used in equity valuation multiples.",
            source_references=_refs_for([eps]),
            status="calculated" if eps is not None else "unavailable",
        )
    )

    # Price-to-Earnings Ratio ONLY when valid market price data exists
    pe_val = None
    pe_missing = []
    pe_notes = ""
    if market_price is not None and market_price > 0 and eps is not None and eps.value > 0:
        pe_val = round(market_price / eps.value, 2)
        pe_notes = f"Calculated using verified market price ({market_price:,.2f}) from {market_price_source or 'external market data'}."
    else:
        if market_price is None or market_price <= 0:
            pe_missing.append("market_price")
        if eps is None or eps.value <= 0:
            pe_missing.append("positive_eps")
        pe_notes = "Price-to-Earnings is only calculated when valid market price data and positive EPS exist; never fabricated."

    results.append(
        CalculatedRatioResult(
            category="valuation",
            ratio_key="price_to_earnings",
            ratio_name="Price-to-Earnings (P/E) Ratio",
            value=pe_val,
            unit="x",
            formula="Market Share Price / Earnings Per Share",
            inputs_used={
                **({"market_price": market_price} if market_price is not None else {}),
                **({"eps": eps.value} if eps is not None else {}),
            },
            missing_inputs=pe_missing,
            calculation_notes=pe_notes,
            simple_explanation="Shows how many years of current earnings investors are paying for one share.",
            professional_explanation="Equity valuation multiple comparing share price against trailing or reported EPS.",
            source_references=_refs_for([eps]),
            status="calculated" if pe_val is not None else "unavailable",
        )
    )

    # Book Value Per Share (when equity and shares_outstanding or implied shares from net_profit/eps exist)
    bvps_val = None
    bvps_missing = []
    bvps_inputs: Dict[str, Any] = {}
    bvps_notes = ""
    inferred_shares = shares_outstanding
    if inferred_shares is None and net_prof is not None and eps is not None and eps.value != 0:
        inferred_shares = net_prof.value / eps.value
        bvps_notes = "Implied share count derived from Net Profit / EPS."
    if equity is not None and inferred_shares is not None and inferred_shares > 0:
        bvps_val = round(equity.value / inferred_shares, 2)
        bvps_inputs = {"shareholders_equity": equity.value, "shares": round(inferred_shares, 2)}
        if not bvps_notes:
            bvps_notes = "Calculated from Shareholders' Equity / Shares Outstanding."
    else:
        if equity is None:
            bvps_missing.append("shareholders_equity")
        if inferred_shares is None or inferred_shares <= 0:
            bvps_missing.append("shares_outstanding")
        bvps_notes = "Requires Shareholders' Equity and valid share count."

    results.append(
        CalculatedRatioResult(
            category="valuation",
            ratio_key="book_value_per_share",
            ratio_name="Book Value Per Share",
            value=bvps_val,
            unit=equity.currency if equity else "currency",
            formula="Shareholders' Equity / Shares Outstanding",
            inputs_used=bvps_inputs,
            missing_inputs=bvps_missing,
            calculation_notes=bvps_notes,
            simple_explanation="Net accounting asset value backing each share if all assets were sold and debts paid.",
            professional_explanation="Per-share accounting net asset value benchmarked against market price for P/B valuation.",
            source_references=_refs_for([equity, net_prof, eps]),
            status="calculated" if bvps_val is not None else "unavailable",
        )
    )

    return results
