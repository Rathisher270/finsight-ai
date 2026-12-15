from dataclasses import dataclass
import re
from typing import Any, Dict, List, Optional, Tuple

from app.document_processing.extractor import ExtractedPage, detect_unit_scale
from app.financial.normalizer import canonical_unit_scale, normalize_value, parse_financial_number


@dataclass
class MetricSpec:
    key: str
    name: str
    category: str  # income_statement | balance_sheet | cash_flow
    aliases: List[str]
    is_per_share: bool = False


METRIC_SPECS: List[MetricSpec] = [
    # Income Statement
    MetricSpec("revenue", "Revenue", "income_statement", [
        "total revenue", "revenue from operations", "net revenue", "sales revenue", "net sales", "total sales", "revenue", "turnover", "total income"
    ]),
    MetricSpec("cogs", "Cost of Goods Sold", "income_statement", [
        "cost of goods sold", "cost of revenue", "cost of sales", "cost of materials consumed", "cogs", "direct costs"
    ]),
    MetricSpec("gross_profit", "Gross Profit", "income_statement", [
        "gross profit", "gross margin profit", "gross income"
    ]),
    MetricSpec("operating_expenses", "Operating Expenses", "income_statement", [
        "total operating expenses", "operating expenses", "opex", "selling general and administrative", "sg&a"
    ]),
    MetricSpec("operating_income", "Operating Income", "income_statement", [
        "operating income", "operating profit", "ebit", "profit from operations", "income from operations"
    ]),
    MetricSpec("ebitda", "EBITDA", "income_statement", [
        "ebitda", "adjusted ebitda", "operating profit before depreciation"
    ]),
    MetricSpec("interest_expense", "Interest Expense", "income_statement", [
        "interest expense", "finance costs", "interest and finance charges", "finance cost"
    ]),
    MetricSpec("net_profit", "Net Profit", "income_statement", [
        "net profit", "net income", "profit after tax", "pat", "profit for the year", "profit for the period", "net earnings"
    ]),
    MetricSpec("eps", "Earnings Per Share", "income_statement", [
        "diluted earnings per share", "basic earnings per share", "earnings per share", "diluted eps", "basic eps", "eps"
    ], is_per_share=True),

    # Balance Sheet
    MetricSpec("total_assets", "Total Assets", "balance_sheet", ["total assets"]),
    MetricSpec("current_assets", "Current Assets", "balance_sheet", ["total current assets", "current assets"]),
    MetricSpec("non_current_assets", "Non-current Assets", "balance_sheet", [
        "total non-current assets", "non-current assets", "non current assets", "fixed assets"
    ]),
    MetricSpec("inventory", "Inventory", "balance_sheet", ["inventories", "inventory"]),
    MetricSpec("accounts_receivable", "Accounts Receivable", "balance_sheet", [
        "trade receivables", "accounts receivable", "receivables"
    ]),
    MetricSpec("cash_and_equivalents", "Cash and Cash Equivalents", "balance_sheet", [
        "cash and cash equivalents", "cash & cash equivalents", "cash and bank balances", "cash"
    ]),
    MetricSpec("current_liabilities", "Current Liabilities", "balance_sheet", [
        "total current liabilities", "current liabilities"
    ]),
    MetricSpec("total_liabilities", "Total Liabilities", "balance_sheet", ["total liabilities"]),
    MetricSpec("shareholders_equity", "Shareholders' Equity", "balance_sheet", [
        "total shareholders' equity", "shareholders' equity", "stockholders' equity", "total equity", "net worth", "shareholders equity"
    ]),
    MetricSpec("total_debt", "Total Debt", "balance_sheet", [
        "total debt", "total borrowings", "long-term and short-term debt", "borrowings", "long-term debt"
    ]),

    # Cash Flow
    MetricSpec("operating_cash_flow", "Operating Cash Flow", "cash_flow", [
        "net cash provided by operating activities", "net cash from operating activities",
        "cash flow from operating activities", "operating cash flow", "cash generated from operations"
    ]),
    MetricSpec("investing_cash_flow", "Investing Cash Flow", "cash_flow", [
        "net cash used in investing activities", "net cash from investing activities",
        "cash flow from investing activities", "investing cash flow"
    ]),
    MetricSpec("financing_cash_flow", "Financing Cash Flow", "cash_flow", [
        "net cash used in financing activities", "net cash from financing activities",
        "cash flow from financing activities", "financing cash flow"
    ]),
    MetricSpec("capital_expenditure", "Capital Expenditure", "cash_flow", [
        "capital expenditure", "capital expenditures", "capex", "purchase of property, plant and equipment", "additions to ppe"
    ]),
    MetricSpec("free_cash_flow", "Free Cash Flow", "cash_flow", ["free cash flow", "fcf"]),
]


@dataclass
class ExtractedMetricCandidate:
    statement_category: str
    metric_key: str
    metric_name: str
    period_label: str
    period_type: str
    raw_value: float
    currency: str
    unit_scale: str
    normalized_value: float
    normalized_millions: float
    source_page: int
    table_reference: str
    source_snippet: str
    extraction_confidence: float


def _normalize_label(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s&'-]", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _match_metric_spec(label: str) -> Optional[MetricSpec]:
    norm = _normalize_label(label)
    if not norm or len(norm) > 95:
        return None
    best: Optional[Tuple[int, MetricSpec]] = None
    for spec in METRIC_SPECS:
        for alias in spec.aliases:
            if norm == alias:
                return spec
            if alias in norm:
                score = len(alias)
                if best is None or score > best[0]:
                    best = (score, spec)
    return best[1] if best else None


def _parse_period_headers(header_row: List[str], default_period: str) -> Dict[int, str]:
    col_periods: Dict[int, str] = {}
    for col_idx, cell in enumerate(header_row):
        c = str(cell).strip()
        if not c:
            continue
        q_m = re.search(r"\b(Q[1-4]\s*(?:FY)?\s*20\d{2})\b", c, re.IGNORECASE)
        if q_m:
            col_periods[col_idx] = re.sub(r"\s+", " ", q_m.group(1).upper())
            continue
        fy_m = re.search(r"\b(?:FY\s*)?(20[1-3]\d)(?:-\d{2,4})?\b", c, re.IGNORECASE)
        if fy_m:
            col_periods[col_idx] = f"FY{fy_m.group(1)}"
    if not col_periods and len(header_row) >= 2:
        col_periods[1] = default_period
    return col_periods


def _infer_period_type(period_label: str) -> str:
    return "quarterly" if period_label.upper().startswith("Q") else "annual"


def extract_metrics_from_pages(
    pages: List[ExtractedPage],
    default_currency: str,
    default_period: Optional[str],
    default_scale: str,
) -> List[ExtractedMetricCandidate]:
    fallback_period = default_period or "FY2025"
    candidates: List[ExtractedMetricCandidate] = []
    seen_keys = set()  # (metric_key, period_label)

    # 1. Extract from structured tables first (higher confidence)
    for page in pages:
        page_scale = detect_unit_scale(page.raw_text) if page.raw_text else default_scale
        if page_scale == "units":
            page_scale = default_scale

        for table in page.tables:
            rows = table.get("rows") or []
            if len(rows) < 2:
                continue

            # Find header row with period columns
            header_idx = 0
            col_periods: Dict[int, str] = {}
            for r_i in range(min(3, len(rows))):
                parsed = _parse_period_headers(rows[r_i], fallback_period)
                if parsed and any(p != fallback_period or re.search(r"20\d{2}", str(c)) for c in rows[r_i] for p in [parsed]):
                    col_periods = parsed
                    header_idx = r_i
                    break
            if not col_periods:
                col_periods = _parse_period_headers(rows[0], fallback_period)

            # Check table header rows for unit scale override
            header_blob = " ".join(" ".join(r) for r in rows[:3])
            tbl_scale = detect_unit_scale(header_blob)
            active_scale = tbl_scale if tbl_scale != "units" else page_scale

            for row in rows[header_idx + 1:]:
                if not row:
                    continue
                label = str(row[0]).strip()
                spec = _match_metric_spec(label)
                if not spec:
                    continue

                for col_idx, p_label in col_periods.items():
                    if col_idx >= len(row):
                        continue
                    cell_val = str(row[col_idx]).strip()
                    effective_scale = "units" if spec.is_per_share else active_scale
                    raw_num, detected_cell_scale = parse_financial_number(cell_val, effective_scale)
                    if raw_num is None:
                        continue
                    final_scale = "units" if spec.is_per_share else canonical_unit_scale(detected_cell_scale)
                    norm_val, norm_mil = normalize_value(raw_num, final_scale)
                    if norm_val is None or norm_mil is None:
                        continue

                    dedup_key = (spec.key, p_label)
                    if dedup_key in seen_keys:
                        continue
                    seen_keys.add(dedup_key)

                    candidates.append(
                        ExtractedMetricCandidate(
                            statement_category=spec.category,
                            metric_key=spec.key,
                            metric_name=spec.name,
                            period_label=p_label,
                            period_type=_infer_period_type(p_label),
                            raw_value=raw_num,
                            currency=default_currency,
                            unit_scale=final_scale,
                            normalized_value=norm_val,
                            normalized_millions=norm_mil,
                            source_page=page.page_number,
                            table_reference=table.get("table_name", f"Page {page.page_number} Table"),
                            source_snippet=f"{label}: {cell_val} ({p_label})",
                            extraction_confidence=0.92 if page.extraction_method != "ocr" else 0.78,
                        )
                    )

    # 2. Line-by-line text extraction fallback for narrative or pipe/space separated tables
    for page in pages:
        page_scale = detect_unit_scale(page.raw_text) if page.raw_text else default_scale
        if page_scale == "units":
            page_scale = default_scale

        for line in page.raw_text.splitlines():
            stripped = line.strip()
            if not stripped or len(stripped) < 4:
                continue

            # Split on pipes, tabs, colon, or 2+ spaces
            parts = [p.strip() for p in re.split(r"\s*\|\s*|\t+|:\s+|\s{2,}", stripped) if p.strip()]
            if len(parts) < 2:
                # Try label followed by single value at end of line
                m = re.match(r"^([A-Za-z][A-Za-z\s,&'()-]{2,65}?)\s+([₹$€£]?\(?[+-]?[\d,]+(?:\.\d+)?\)?(?:\s*(?:Cr|Crores?|Lakhs?|M|Mn|Millions?|B|Bn|Billions?|K))?)$", stripped, re.IGNORECASE)
                if m:
                    parts = [m.group(1).strip(), m.group(2).strip()]
                else:
                    continue

            label = parts[0]
            spec = _match_metric_spec(label)
            if not spec:
                continue

            # Check if line has period tag inline
            line_period = fallback_period
            pm = re.search(r"\b(Q[1-4]\s*(?:FY)?\s*20\d{2}|FY\s*20\d{2})\b", stripped, re.IGNORECASE)
            if pm:
                line_period = re.sub(r"\s+", " ", pm.group(1).upper())

            for token in parts[1:]:
                effective_scale = "units" if spec.is_per_share else page_scale
                raw_num, detected_scale = parse_financial_number(token, effective_scale)
                if raw_num is None:
                    continue
                final_scale = "units" if spec.is_per_share else canonical_unit_scale(detected_scale)
                norm_val, norm_mil = normalize_value(raw_num, final_scale)
                if norm_val is None or norm_mil is None:
                    continue

                dedup_key = (spec.key, line_period)
                if dedup_key in seen_keys:
                    break
                seen_keys.add(dedup_key)

                candidates.append(
                    ExtractedMetricCandidate(
                        statement_category=spec.category,
                        metric_key=spec.key,
                        metric_name=spec.name,
                        period_label=line_period,
                        period_type=_infer_period_type(line_period),
                        raw_value=raw_num,
                        currency=default_currency,
                        unit_scale=final_scale,
                        normalized_value=norm_val,
                        normalized_millions=norm_mil,
                        source_page=page.page_number,
                        table_reference=f"{page.section_title} (Text Line)",
                        source_snippet=stripped[:240],
                        extraction_confidence=0.81 if page.extraction_method != "ocr" else 0.68,
                    )
                )
                break

    return candidates
