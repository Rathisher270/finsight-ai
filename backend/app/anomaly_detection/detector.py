from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import numpy as np
from sklearn.ensemble import IsolationForest


@dataclass
class PeriodSnapshot:
    period_label: str
    metrics: Dict[str, float]  # metric_key -> normalized_millions
    sources: Dict[str, Dict[str, Any]] = field(default_factory=dict)


@dataclass
class DetectedAnomalyResult:
    title: str
    period_label: str
    metric_key: str
    metric_name: str
    actual_value: Optional[float]
    previous_value: Optional[float]
    percentage_change: Optional[float]
    z_score: Optional[float]
    detection_method: str  # isolation_forest | z_score | iqr | pct_change | rule_validation
    severity: str  # critical | high | medium | low
    explanation: str
    supporting_source: Dict[str, Any] = field(default_factory=dict)


METRIC_DISPLAY = {
    "revenue": "Revenue",
    "cogs": "Cost of Goods Sold",
    "operating_expenses": "Operating Expenses",
    "net_profit": "Net Profit",
    "total_debt": "Total Debt",
    "operating_cash_flow": "Operating Cash Flow",
    "free_cash_flow": "Free Cash Flow",
    "total_assets": "Total Assets",
    "shareholders_equity": "Shareholders' Equity",
    "current_assets": "Current Assets",
    "current_liabilities": "Current Liabilities",
}


def _pct_change(curr: float, prev: float) -> Optional[float]:
    if prev == 0:
        return None
    return round(((curr - prev) / abs(prev)) * 100.0, 2)


def detect_financial_anomalies(snapshots: List[PeriodSnapshot]) -> List[DetectedAnomalyResult]:
    """
    Runs statistical, ML (Isolation Forest), and financial-rule checks across ordered period snapshots.
    Every finding is framed as an investigation signal, never an accusation of fraud.
    """
    if not snapshots:
        return []

    anomalies: List[DetectedAnomalyResult] = []
    seen = set()  # (period_label, metric_key, title)

    def add_item(item: DetectedAnomalyResult):
        sig = (item.period_label, item.metric_key, item.title)
        if sig not in seen:
            seen.add(sig)
            anomalies.append(item)

    # 1. Period-over-period percentage change & rule-based checks
    for i in range(len(snapshots)):
        curr = snapshots[i]
        prev = snapshots[i - 1] if i > 0 else None
        m = curr.metrics
        pm = prev.metrics if prev else {}

        # Sudden revenue decline
        if "revenue" in m and "revenue" in pm:
            pct = _pct_change(m["revenue"], pm["revenue"])
            if pct is not None and pct <= -15.0:
                sev = "critical" if pct <= -30.0 else "high"
                add_item(DetectedAnomalyResult(
                    title="Significant Revenue Contraction",
                    period_label=curr.period_label,
                    metric_key="revenue",
                    metric_name="Revenue",
                    actual_value=m["revenue"],
                    previous_value=pm["revenue"],
                    percentage_change=pct,
                    z_score=None,
                    detection_method="pct_change",
                    severity=sev,
                    explanation=(
                        f"Revenue changed by {pct:+.2f}% from {pm['revenue']:,.2f}M ({prev.period_label}) "
                        f"to {m['revenue']:,.2f}M ({curr.period_label}). Investigation signal: review segment demand, pricing, or divestitures."
                    ),
                    supporting_source=curr.sources.get("revenue", {}),
                ))

        # Unusual expense increase
        for exp_key in ("operating_expenses", "cogs"):
            if exp_key in m and exp_key in pm:
                pct = _pct_change(m[exp_key], pm[exp_key])
                rev_pct = _pct_change(m["revenue"], pm["revenue"]) if ("revenue" in m and "revenue" in pm) else None
                if pct is not None and pct >= 25.0 and (rev_pct is None or pct - rev_pct >= 15.0):
                    add_item(DetectedAnomalyResult(
                        title=f"Unusual {METRIC_DISPLAY.get(exp_key, exp_key)} Surge",
                        period_label=curr.period_label,
                        metric_key=exp_key,
                        metric_name=METRIC_DISPLAY.get(exp_key, exp_key),
                        actual_value=m[exp_key],
                        previous_value=pm[exp_key],
                        percentage_change=pct,
                        z_score=None,
                        detection_method="pct_change",
                        severity="high" if pct >= 40.0 else "medium",
                        explanation=(
                            f"{METRIC_DISPLAY.get(exp_key, exp_key)} rose by {pct:+.2f}% outpacing top-line movement. "
                            "Investigation signal: examine cost inflation, one-off charges, or margin compression."
                        ),
                        supporting_source=curr.sources.get(exp_key, {}),
                    ))

        # Rapid debt growth
        if "total_debt" in m and "total_debt" in pm:
            pct = _pct_change(m["total_debt"], pm["total_debt"])
            if pct is not None and pct >= 30.0:
                add_item(DetectedAnomalyResult(
                    title="Rapid Total Debt Expansion",
                    period_label=curr.period_label,
                    metric_key="total_debt",
                    metric_name="Total Debt",
                    actual_value=m["total_debt"],
                    previous_value=pm["total_debt"],
                    percentage_change=pct,
                    z_score=None,
                    detection_method="pct_change",
                    severity="high" if pct >= 50.0 else "medium",
                    explanation=(
                        f"Total Debt increased by {pct:+.2f}% from {pm['total_debt']:,.2f}M to {m['total_debt']:,.2f}M. "
                        "Investigation signal: inspect debt maturity schedules, interest burden, and capital allocation."
                    ),
                    supporting_source=curr.sources.get("total_debt", {}),
                ))

        # Declining operating cash flow
        if "operating_cash_flow" in m and "operating_cash_flow" in pm:
            pct = _pct_change(m["operating_cash_flow"], pm["operating_cash_flow"])
            if pct is not None and pct <= -20.0:
                add_item(DetectedAnomalyResult(
                    title="Operating Cash Flow Decline",
                    period_label=curr.period_label,
                    metric_key="operating_cash_flow",
                    metric_name="Operating Cash Flow",
                    actual_value=m["operating_cash_flow"],
                    previous_value=pm["operating_cash_flow"],
                    percentage_change=pct,
                    z_score=None,
                    detection_method="pct_change",
                    severity="high" if m["operating_cash_flow"] < 0 else "medium",
                    explanation=(
                        f"Operating Cash Flow fell by {pct:+.2f}% from {pm['operating_cash_flow']:,.2f}M to {m['operating_cash_flow']:,.2f}M. "
                        "Investigation signal: inspect working capital build-up (receivables/inventory) or lower cash conversion."
                    ),
                    supporting_source=curr.sources.get("operating_cash_flow", {}),
                ))

        # Profit growth without corresponding cash flow growth
        if all(k in m and k in pm for k in ("net_profit", "operating_cash_flow")):
            np_pct = _pct_change(m["net_profit"], pm["net_profit"])
            ocf_pct = _pct_change(m["operating_cash_flow"], pm["operating_cash_flow"])
            if np_pct is not None and ocf_pct is not None and np_pct >= 10.0 and ocf_pct <= -10.0:
                add_item(DetectedAnomalyResult(
                    title="Profit vs. Cash Flow Divergence",
                    period_label=curr.period_label,
                    metric_key="operating_cash_flow",
                    metric_name="Net Profit vs Operating Cash Flow",
                    actual_value=m["operating_cash_flow"],
                    previous_value=pm["operating_cash_flow"],
                    percentage_change=ocf_pct,
                    z_score=None,
                    detection_method="rule_validation",
                    severity="high",
                    explanation=(
                        f"Net Profit grew {np_pct:+.2f}% while Operating Cash Flow moved {ocf_pct:+.2f}%. "
                        "Investigation signal (not proof of misconduct): evaluate accrual quality, receivable collections, or one-off non-cash gains."
                    ),
                    supporting_source=curr.sources.get("operating_cash_flow", curr.sources.get("net_profit", {})),
                ))

        # Negative Free Cash Flow
        fcf_val = m.get("free_cash_flow")
        if fcf_val is None and "operating_cash_flow" in m and "capital_expenditure" in m:
            fcf_val = m["operating_cash_flow"] - abs(m["capital_expenditure"])
        if fcf_val is not None and fcf_val < 0:
            prev_fcf = pm.get("free_cash_flow")
            add_item(DetectedAnomalyResult(
                title="Negative Free Cash Flow",
                period_label=curr.period_label,
                metric_key="free_cash_flow",
                metric_name="Free Cash Flow",
                actual_value=round(fcf_val, 4),
                previous_value=prev_fcf,
                percentage_change=_pct_change(fcf_val, prev_fcf) if prev_fcf is not None else None,
                z_score=None,
                detection_method="rule_validation",
                severity="medium" if fcf_val > -50 else "high",
                explanation=(
                    f"Free Cash Flow is negative ({fcf_val:,.2f}M) in {curr.period_label}. "
                    "Investigation signal: verify whether negative FCF reflects growth CapEx or operating cash shortfalls."
                ),
                supporting_source=curr.sources.get("free_cash_flow", curr.sources.get("operating_cash_flow", {})),
            ))

        # Liquidity ratio drop rule
        if "current_assets" in m and "current_liabilities" in m and m["current_liabilities"] > 0:
            curr_ratio = m["current_assets"] / m["current_liabilities"]
            if curr_ratio < 1.0:
                add_item(DetectedAnomalyResult(
                    title="Current Ratio Below 1.0x Threshold",
                    period_label=curr.period_label,
                    metric_key="current_assets",
                    metric_name="Current Ratio",
                    actual_value=round(curr_ratio, 2),
                    previous_value=None,
                    percentage_change=None,
                    z_score=None,
                    detection_method="rule_validation",
                    severity="high" if curr_ratio < 0.8 else "medium",
                    explanation=(
                        f"Current Ratio is {curr_ratio:.2f}x (< 1.0x), meaning current liabilities exceed current assets. "
                        "Investigation signal: review short-term credit lines and upcoming maturity obligations."
                    ),
                    supporting_source=curr.sources.get("current_liabilities", {}),
                ))

    # 2. Statistical Z-score and IQR across >= 3 periods
    if len(snapshots) >= 3:
        for metric_key, metric_label in METRIC_DISPLAY.items():
            series = [(s.period_label, s.metrics[metric_key], s.sources.get(metric_key, {})) for s in snapshots if metric_key in s.metrics]
            if len(series) < 3:
                continue
            vals = np.array([x[1] for x in series], dtype=float)
            mean = float(np.mean(vals))
            std = float(np.std(vals, ddof=0))
            q1, q3 = float(np.percentile(vals, 25)), float(np.percentile(vals, 75))
            iqr = q3 - q1

            for idx, (p_label, val, src) in enumerate(series):
                z = (val - mean) / std if std > 1e-9 else 0.0
                is_iqr_outlier = iqr > 1e-9 and (val < (q1 - 1.5 * iqr) or val > (q3 + 1.5 * iqr))
                if abs(z) >= 1.75 or is_iqr_outlier:
                    method = "z_score" if abs(z) >= 1.75 else "iqr"
                    prev_val = series[idx - 1][1] if idx > 0 else None
                    add_item(DetectedAnomalyResult(
                        title=f"Statistical Outlier in {metric_label}",
                        period_label=p_label,
                        metric_key=metric_key,
                        metric_name=metric_label,
                        actual_value=val,
                        previous_value=prev_val,
                        percentage_change=_pct_change(val, prev_val) if prev_val is not None else None,
                        z_score=round(z, 2),
                        detection_method=method,
                        severity="high" if abs(z) >= 2.2 else "medium",
                        explanation=(
                            f"{metric_label} ({val:,.2f}M) in {p_label} deviates materially from the multi-period distribution "
                            f"(Z-score: {z:+.2f}). Investigation signal: verify structural shifts or one-time events."
                        ),
                        supporting_source=src,
                    ))

    # 3. Isolation Forest multivariate anomaly detection when >= 4 periods have overlapping features
    feature_keys = ["revenue", "net_profit", "total_debt", "operating_cash_flow"]
    valid_rows = []
    valid_snapshots = []
    for s in snapshots:
        if all(k in s.metrics for k in feature_keys):
            valid_rows.append([s.metrics[k] for k in feature_keys])
            valid_snapshots.append(s)

    if len(valid_rows) >= 4:
        X = np.array(valid_rows, dtype=float)
        # Standardize features safely
        stds = np.std(X, axis=0)
        stds[stds < 1e-9] = 1.0
        X_scaled = (X - np.mean(X, axis=0)) / stds
        iso = IsolationForest(contamination=0.2, random_state=42)
        preds = iso.fit_predict(X_scaled)
        scores = iso.decision_function(X_scaled)
        for idx, pred in enumerate(preds):
            if pred == -1:
                snap = valid_snapshots[idx]
                add_item(DetectedAnomalyResult(
                    title="Multivariate Financial Pattern Outlier (Isolation Forest)",
                    period_label=snap.period_label,
                    metric_key="revenue",
                    metric_name="Multi-Metric Profile",
                    actual_value=snap.metrics.get("revenue"),
                    previous_value=None,
                    percentage_change=None,
                    z_score=round(float(scores[idx]), 3),
                    detection_method="isolation_forest",
                    severity="medium",
                    explanation=(
                        f"Isolation Forest flagged {snap.period_label} based on the joint relationship across Revenue, "
                        "Net Profit, Total Debt, and Operating Cash Flow. Investigation signal: compare operational drivers across periods."
                    ),
                    supporting_source=snap.sources.get("revenue", {}),
                ))

    severity_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    anomalies.sort(key=lambda a: (severity_rank.get(a.severity, 9), a.period_label))
    return anomalies
