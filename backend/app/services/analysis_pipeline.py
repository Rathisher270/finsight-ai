from datetime import datetime, timezone
import re
from typing import Dict, List, Optional
from sqlalchemy.orm import Session

from app.anomaly_detection.detector import PeriodSnapshot, detect_financial_anomalies
from app.document_processing.extractor import extract_document_content
from app.financial.metric_extractor import extract_metrics_from_pages
from app.financial.normalizer import normalize_value
from app.financial.ratios import MetricValueRef, compute_ratios_for_period
from app.models.entities import (
    Company,
    Document,
    DocumentChunk,
    DocumentEmbedding,
    DocumentPage,
    ExternalMarketData,
    ExtractedFinancialMetric,
    FinancialAnomaly,
    FinancialRatio,
    FinancialStatement,
    ReportingPeriod,
    RiskAssessment,
    User,
    UserProfile,
    new_uuid,
)
from app.rag.chunker import chunk_extracted_pages
from app.rag.embeddings import generate_embedding
from app.risk_engine.scorer import evaluate_company_risks


def _period_sort_key(label: str) -> tuple:
    q_m = re.search(r"Q([1-4]).*?(20\d{2})", label, re.IGNORECASE)
    if q_m:
        return (int(q_m.group(2)), int(q_m.group(1)))
    y_m = re.search(r"(20\d{2})", label)
    if y_m:
        return (int(y_m.group(1)), 5)
    return (0, 0)


def get_or_create_company(
    db: Session,
    owner_id: str,
    name: str,
    currency: str = "USD",
    ticker: Optional[str] = None,
    exchange: Optional[str] = None,
    sector: Optional[str] = None,
    country: Optional[str] = None,
    is_demo: bool = False,
) -> Company:
    clean_name = name.strip()[:200] or "Unnamed Company"
    norm = re.sub(r"\s+", " ", clean_name.lower()).strip()
    existing = (
        db.query(Company)
        .filter(Company.owner_id == owner_id, Company.normalized_name == norm)
        .first()
    )
    if existing:
        if ticker and not existing.ticker:
            existing.ticker = ticker
        if exchange and not existing.exchange:
            existing.exchange = exchange
        return existing

    comp = Company(
        id=new_uuid(),
        owner_id=owner_id,
        name=clean_name,
        normalized_name=norm,
        ticker=ticker,
        exchange=exchange,
        sector=sector,
        country=country,
        default_currency=currency,
        is_demo=is_demo,
    )
    db.add(comp)
    db.flush()
    return comp


def get_or_create_period(
    db: Session,
    owner_id: str,
    company_id: str,
    period_label: str,
) -> ReportingPeriod:
    label = period_label.strip().upper()
    existing = (
        db.query(ReportingPeriod)
        .filter(
            ReportingPeriod.owner_id == owner_id,
            ReportingPeriod.company_id == company_id,
            ReportingPeriod.period_label == label,
        )
        .first()
    )
    if existing:
        return existing

    q_m = re.search(r"Q([1-4]).*?(20\d{2})", label)
    y_m = re.search(r"(20\d{2})", label)
    period = ReportingPeriod(
        id=new_uuid(),
        owner_id=owner_id,
        company_id=company_id,
        period_label=label,
        period_type="quarterly" if q_m else "annual",
        fiscal_year=int(q_m.group(2)) if q_m else (int(y_m.group(1)) if y_m else None),
        fiscal_quarter=int(q_m.group(1)) if q_m else None,
    )
    db.add(period)
    db.flush()
    return period


def recompute_company_analytics(db: Session, owner_id: str, company_id: str) -> None:
    """
    Recomputes ratios, ML/statistical anomalies, and explainable risk scores
    for a company from its stored extracted/verified metrics.
    """
    metrics_rows = (
        db.query(ExtractedFinancialMetric, Document)
        .outerjoin(Document, Document.id == ExtractedFinancialMetric.document_id)
        .filter(
            ExtractedFinancialMetric.owner_id == owner_id,
            ExtractedFinancialMetric.company_id == company_id,
        )
        .all()
    )
    if not metrics_rows:
        return

    # Group metrics by period_label
    by_period: Dict[str, Dict[str, MetricValueRef]] = {}
    snapshots_map: Dict[str, PeriodSnapshot] = {}

    for m, doc in metrics_rows:
        if m.normalized_millions is None:
            continue
        p_label = m.period_label
        by_period.setdefault(p_label, {})
        snapshots_map.setdefault(p_label, PeriodSnapshot(period_label=p_label, metrics={}, sources={}))

        # Prefer user-verified or higher-confidence values when duplicates exist
        existing_ref = by_period[p_label].get(m.metric_key)
        if existing_ref is not None and not m.is_verified:
            continue

        val_for_ratio = m.raw_value if m.metric_key == "eps" else m.normalized_millions
        if val_for_ratio is None:
            continue

        by_period[p_label][m.metric_key] = MetricValueRef(
            key=m.metric_key,
            value=val_for_ratio,
            currency=m.currency,
            period_label=p_label,
            source_page=m.source_page,
            table_reference=m.table_reference,
            document_id=m.document_id,
            document_name=doc.original_filename if doc else None,
        )
        snapshots_map[p_label].metrics[m.metric_key] = m.normalized_millions
        snapshots_map[p_label].sources[m.metric_key] = {
            "document_id": m.document_id,
            "document_name": doc.original_filename if doc else None,
            "page": m.source_page,
            "table": m.table_reference,
            "raw_value": m.raw_value,
            "unit_scale": m.unit_scale,
            "currency": m.currency,
        }

    ordered_periods = sorted(by_period.keys(), key=_period_sort_key)

    # Clear previous computed ratios, anomalies, and risks for this company
    db.query(FinancialRatio).filter(
        FinancialRatio.owner_id == owner_id,
        FinancialRatio.company_id == company_id,
    ).delete()
    db.query(FinancialAnomaly).filter(
        FinancialAnomaly.owner_id == owner_id,
        FinancialAnomaly.company_id == company_id,
        FinancialAnomaly.review_status == "open",
    ).delete()
    db.query(RiskAssessment).filter(
        RiskAssessment.owner_id == owner_id,
        RiskAssessment.company_id == company_id,
    ).delete()

    # Check if valid external market price exists for valuation P/E ratio
    ext_price_row = (
        db.query(ExternalMarketData)
        .filter(
            ExternalMarketData.owner_id == owner_id,
            ExternalMarketData.company_id == company_id,
        )
        .order_by(ExternalMarketData.retrieval_date.desc())
        .first()
    )
    market_price = None
    market_price_source = None
    shares_out = None
    if ext_price_row and isinstance(ext_price_row.payload, dict):
        if isinstance(ext_price_row.payload.get("share_price"), (int, float)):
            market_price = float(ext_price_row.payload["share_price"])
            market_price_source = f"{ext_price_row.provider} ({ext_price_row.retrieval_date.date()})"
        if isinstance(ext_price_row.payload.get("shares_outstanding_millions"), (int, float)):
            shares_out = float(ext_price_row.payload["shares_outstanding_millions"])

    docs_for_company = (
        db.query(Document)
        .filter(Document.owner_id == owner_id, Document.company_id == company_id)
        .all()
    )
    failed_pages_total = sum(len(d.failed_pages or []) for d in docs_for_company)
    low_conf_count = sum(1 for m, _ in metrics_rows if m.extraction_confidence < 0.75)

    # Compute ratios and risk assessments per period
    for idx, p_label in enumerate(ordered_periods):
        curr_refs = by_period[p_label]
        prev_refs = by_period[ordered_periods[idx - 1]] if idx > 0 else None
        period_obj = get_or_create_period(db, owner_id, company_id, p_label)

        computed_ratios = compute_ratios_for_period(
            current_metrics=curr_refs,
            previous_metrics=prev_refs,
            market_price=market_price if idx == len(ordered_periods) - 1 else None,
            market_price_source=market_price_source,
            shares_outstanding=shares_out,
        )

        ratio_lookup: Dict[str, Optional[float]] = {}
        for r in computed_ratios:
            ratio_lookup[r.ratio_key] = r.value
            db.add(
                FinancialRatio(
                    owner_id=owner_id,
                    company_id=company_id,
                    reporting_period_id=period_obj.id,
                    period_label=p_label,
                    category=r.category,
                    ratio_key=r.ratio_key,
                    ratio_name=r.ratio_name,
                    value=r.value,
                    unit=r.unit,
                    formula=r.formula,
                    inputs_used=r.inputs_used,
                    missing_inputs=r.missing_inputs,
                    calculation_notes=r.calculation_notes,
                    simple_explanation=r.simple_explanation,
                    professional_explanation=r.professional_explanation,
                    source_references=r.source_references,
                    status=r.status,
                )
            )

        curr_snap = snapshots_map[p_label]
        prev_snap = snapshots_map[ordered_periods[idx - 1]] if idx > 0 else None
        risks = evaluate_company_risks(
            period_label=p_label,
            metrics=curr_snap.metrics,
            ratios=ratio_lookup,
            prior_metrics=prev_snap.metrics if prev_snap else None,
            failed_pages_count=failed_pages_total,
            low_confidence_metrics_count=low_conf_count,
            sources=curr_snap.sources,
        )
        for rk in risks:
            db.add(
                RiskAssessment(
                    owner_id=owner_id,
                    company_id=company_id,
                    period_label=p_label,
                    risk_category=rk.risk_category,
                    risk_level=rk.risk_level,
                    score=rk.score,
                    indicators=rk.indicators,
                    supporting_metrics=rk.supporting_metrics,
                    threshold_rules=rk.threshold_rules,
                    explanation=rk.explanation,
                    source_references=rk.source_references,
                )
            )

    # Anomaly detection across ordered snapshots
    ordered_snaps = [snapshots_map[p] for p in ordered_periods]
    anomalies = detect_financial_anomalies(ordered_snaps)
    for anom in anomalies:
        src = anom.supporting_source or {}
        db.add(
            FinancialAnomaly(
                owner_id=owner_id,
                company_id=company_id,
                document_id=src.get("document_id"),
                title=anom.title,
                period_label=anom.period_label,
                metric_key=anom.metric_key,
                metric_name=anom.metric_name,
                actual_value=anom.actual_value,
                previous_value=anom.previous_value,
                percentage_change=anom.percentage_change,
                z_score=anom.z_score,
                detection_method=anom.detection_method,
                severity=anom.severity,
                explanation=anom.explanation,
                supporting_source=src,
            )
        )

    db.commit()


def run_document_analysis_pipeline(
    db: Session,
    document: Document,
    user: User,
    company_name_override: Optional[str] = None,
    period_override: Optional[str] = None,
    currency_override: Optional[str] = None,
) -> Document:
    """
    Executes the full 14-step document processing pipeline cleanly and atomically.
    """
    document.status = "processing"
    document.error_message = None
    db.commit()

    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    allow_external_ai = bool(profile.external_ai_consent) if profile else user.ai_consent_granted

    try:
        extraction = extract_document_content(document.file_path, document.original_filename)

        # Clear prior derived artifacts for re-analysis
        db.query(DocumentPage).filter(DocumentPage.document_id == document.id).delete()
        db.query(DocumentChunk).filter(DocumentChunk.document_id == document.id).delete()
        db.query(ExtractedFinancialMetric).filter(ExtractedFinancialMetric.document_id == document.id).delete()
        db.query(FinancialStatement).filter(FinancialStatement.document_id == document.id).delete()
        db.flush()

        comp_name = company_name_override or extraction.detected_company_name or "Analyzed Company"
        currency = (currency_override or extraction.detected_currency or "USD").upper()
        period_label = period_override or extraction.detected_period_label or "FY2025"

        company = get_or_create_company(db, user.id, comp_name, currency=currency)
        period = get_or_create_period(db, user.id, company.id, period_label)

        document.company_id = company.id
        document.reporting_period_id = period.id
        document.detected_company_name = comp_name
        document.detected_currency = currency
        document.detected_period_label = period_label
        document.detected_unit_scale = extraction.detected_unit_scale
        document.page_count = extraction.page_count
        document.tables_detected_count = extraction.tables_detected_count
        document.ocr_pages_count = extraction.ocr_pages_count
        document.failed_pages = extraction.failed_pages
        document.processing_warnings = extraction.warnings

        for p in extraction.pages:
            db.add(
                DocumentPage(
                    document_id=document.id,
                    owner_id=user.id,
                    page_number=p.page_number,
                    section_title=p.section_title,
                    raw_text=p.raw_text,
                    extracted_tables=p.tables,
                    extraction_method=p.extraction_method,
                    ocr_confidence=p.ocr_confidence,
                    status=p.status,
                    error_detail=p.error_detail,
                )
            )

        # Extract financial metrics
        metric_candidates = extract_metrics_from_pages(
            pages=extraction.pages,
            default_currency=currency,
            default_period=period_label,
            default_scale=extraction.detected_unit_scale,
        )

        # Group line items per (period_label, statement_category) for FinancialStatement table
        statements_map: Dict[tuple, dict] = {}
        for mc in metric_candidates:
            p_obj = get_or_create_period(db, user.id, company.id, mc.period_label)
            db.add(
                ExtractedFinancialMetric(
                    owner_id=user.id,
                    document_id=document.id,
                    company_id=company.id,
                    reporting_period_id=p_obj.id,
                    statement_category=mc.statement_category,
                    metric_key=mc.metric_key,
                    metric_name=mc.metric_name,
                    period_label=mc.period_label,
                    period_type=mc.period_type,
                    raw_value=mc.raw_value,
                    currency=mc.currency,
                    unit_scale=mc.unit_scale,
                    normalized_value=mc.normalized_value,
                    normalized_millions=mc.normalized_millions,
                    source_page=mc.source_page,
                    table_reference=mc.table_reference,
                    source_snippet=mc.source_snippet,
                    extraction_confidence=mc.extraction_confidence,
                )
            )
            st_key = (mc.period_label, mc.statement_category)
            if st_key not in statements_map:
                statements_map[st_key] = {
                    "period_id": p_obj.id,
                    "currency": mc.currency,
                    "unit_scale": mc.unit_scale,
                    "source_page": mc.source_page,
                    "table_reference": mc.table_reference,
                    "items": {},
                }
            statements_map[st_key]["items"][mc.metric_key] = {
                "name": mc.metric_name,
                "raw_value": mc.raw_value,
                "normalized_millions": mc.normalized_millions,
            }

        for (p_lbl, st_type), st_data in statements_map.items():
            db.add(
                FinancialStatement(
                    owner_id=user.id,
                    document_id=document.id,
                    company_id=company.id,
                    reporting_period_id=st_data["period_id"],
                    statement_type=st_type,
                    currency=st_data["currency"],
                    unit_scale=st_data["unit_scale"],
                    source_page=st_data["source_page"],
                    table_reference=st_data["table_reference"],
                    line_items=st_data["items"],
                )
            )

        # Generate RAG chunks & embeddings
        chunks = chunk_extracted_pages(extraction.pages, reporting_period=period_label)
        for ch in chunks:
            chunk_row = DocumentChunk(
                id=new_uuid(),
                document_id=document.id,
                owner_id=user.id,
                company_id=company.id,
                page_number=ch.page_number,
                chunk_index=ch.chunk_index,
                section_name=ch.section_name,
                reporting_period=ch.reporting_period,
                chunk_type=ch.chunk_type,
                content=ch.content,
                token_estimate=ch.token_estimate,
            )
            db.add(chunk_row)
            db.flush()

            vec, emb_model = generate_embedding(ch.content, allow_external=allow_external_ai)
            db.add(
                DocumentEmbedding(
                    chunk_id=chunk_row.id,
                    document_id=document.id,
                    owner_id=user.id,
                    embedding_model=emb_model,
                    dimensions=len(vec),
                    vector_json=vec,
                )
            )

        document.status = "partial" if extraction.failed_pages else "completed"
        document.analyzed_at = datetime.now(timezone.utc)
        db.commit()

        # Recompute ratios, anomalies, and risks
        recompute_company_analytics(db, user.id, company.id)
        db.refresh(document)
        return document

    except Exception as exc:
        db.rollback()
        document.status = "failed"
        document.error_message = str(exc)
        db.commit()
        raise


def seed_demo_workspace(db: Session, user: User) -> Dict[str, int]:
    """
    Creates an optional, clearly-labelled Demo Workspace with multi-period records
    for two realistic sample companies so users can explore analytics immediately.
    """
    existing_demo = db.query(Company).filter(Company.owner_id == user.id, Company.is_demo.is_(True)).count()
    if existing_demo > 0:
        return {"companies_created": 0, "metrics_created": 0}

    demo_companies = [
        {
            "name": "Apex Cloud Systems Inc. (Demo)",
            "ticker": "APEX",
            "exchange": "NASDAQ",
            "sector": "Enterprise Software",
            "country": "United States",
            "currency": "USD",
            "unit_scale": "millions",
            "doc_name": "Apex_Cloud_Annual_Report_FY2025_Demo.pdf",
            "periods": {
                "FY2023": {
                    "revenue": 1820.0, "cogs": 620.0, "gross_profit": 1200.0, "operating_expenses": 860.0,
                    "operating_income": 340.0, "ebitda": 435.0, "interest_expense": 28.0, "net_profit": 248.0, "eps": 2.48,
                    "total_assets": 2450.0, "current_assets": 980.0, "non_current_assets": 1470.0, "inventory": 65.0,
                    "accounts_receivable": 310.0, "cash_and_equivalents": 490.0, "current_liabilities": 510.0,
                    "total_liabilities": 1120.0, "shareholders_equity": 1330.0, "total_debt": 540.0,
                    "operating_cash_flow": 360.0, "investing_cash_flow": -145.0, "financing_cash_flow": -90.0,
                    "capital_expenditure": 110.0, "free_cash_flow": 250.0,
                },
                "FY2024": {
                    "revenue": 2190.0, "cogs": 730.0, "gross_profit": 1460.0, "operating_expenses": 1010.0,
                    "operating_income": 450.0, "ebitda": 560.0, "interest_expense": 32.0, "net_profit": 332.0, "eps": 3.32,
                    "total_assets": 2890.0, "current_assets": 1140.0, "non_current_assets": 1750.0, "inventory": 78.0,
                    "accounts_receivable": 365.0, "cash_and_equivalents": 560.0, "current_liabilities": 590.0,
                    "total_liabilities": 1290.0, "shareholders_equity": 1600.0, "total_debt": 610.0,
                    "operating_cash_flow": 430.0, "investing_cash_flow": -190.0, "financing_cash_flow": -110.0,
                    "capital_expenditure": 135.0, "free_cash_flow": 295.0,
                },
                "FY2025": {
                    "revenue": 2540.0, "cogs": 840.0, "gross_profit": 1700.0, "operating_expenses": 1190.0,
                    "operating_income": 510.0, "ebitda": 635.0, "interest_expense": 44.0, "net_profit": 395.0, "eps": 3.95,
                    "total_assets": 3410.0, "current_assets": 1250.0, "non_current_assets": 2160.0, "inventory": 95.0,
                    "accounts_receivable": 520.0, "cash_and_equivalents": 495.0, "current_liabilities": 740.0,
                    "total_liabilities": 1680.0, "shareholders_equity": 1730.0, "total_debt": 890.0,
                    "operating_cash_flow": 310.0, "investing_cash_flow": -260.0, "financing_cash_flow": 40.0,
                    "capital_expenditure": 195.0, "free_cash_flow": 115.0,
                },
            },
            "narrative": [
                ("Management Discussion & Analysis", "Apex Cloud Systems Inc. achieved FY2025 revenue of $2,540 million (+16.0% YoY) driven by enterprise AI cloud subscriptions. However, operating cash flow declined to $310 million in FY2025 from $430 million in FY2024 due to an expansion in accounts receivable to $520 million and higher capital expenditure of $195 million for GPU data centers."),
                ("Risk Factors", "Key financial risks include increased total debt rising 45.9% to $890 million to fund cloud infrastructure, customer concentration in top 20 accounts, and lengthening receivables collection cycles."),
                ("Independent Auditor's Report", "The independent auditors issued an unmodified opinion on the FY2025 consolidated financial statements, noting cloud infrastructure capitalization and revenue recognition timing as key audit matters."),
            ],
        },
        {
            "name": "Bharat Horizon Motors Ltd. (Demo)",
            "ticker": "BHMOTORS",
            "exchange": "NSE",
            "sector": "Automotive & EV",
            "country": "India",
            "currency": "INR",
            "unit_scale": "crores",
            "doc_name": "Bharat_Horizon_Motors_FY2025_Annual_Report_Demo.pdf",
            "periods": {
                "FY2023": {
                    "revenue": 14500.0, "cogs": 10200.0, "gross_profit": 4300.0, "operating_expenses": 2650.0,
                    "operating_income": 1650.0, "ebitda": 2120.0, "interest_expense": 340.0, "net_profit": 980.0, "eps": 24.5,
                    "total_assets": 18200.0, "current_assets": 6400.0, "non_current_assets": 11800.0, "inventory": 2100.0,
                    "accounts_receivable": 1850.0, "cash_and_equivalents": 1520.0, "current_liabilities": 5100.0,
                    "total_liabilities": 10400.0, "shareholders_equity": 7800.0, "total_debt": 5200.0,
                    "operating_cash_flow": 1780.0, "investing_cash_flow": -1350.0, "financing_cash_flow": -310.0,
                    "capital_expenditure": 1220.0, "free_cash_flow": 560.0,
                },
                "FY2024": {
                    "revenue": 16800.0, "cogs": 11700.0, "gross_profit": 5100.0, "operating_expenses": 3020.0,
                    "operating_income": 2080.0, "ebitda": 2640.0, "interest_expense": 310.0, "net_profit": 1340.0, "eps": 33.5,
                    "total_assets": 20100.0, "current_assets": 7300.0, "non_current_assets": 12800.0, "inventory": 2250.0,
                    "accounts_receivable": 2050.0, "cash_and_equivalents": 2150.0, "current_liabilities": 5400.0,
                    "total_liabilities": 10800.0, "shareholders_equity": 9300.0, "total_debt": 4850.0,
                    "operating_cash_flow": 2240.0, "investing_cash_flow": -1480.0, "financing_cash_flow": -480.0,
                    "capital_expenditure": 1390.0, "free_cash_flow": 850.0,
                },
                "FY2025": {
                    "revenue": 19100.0, "cogs": 13150.0, "gross_profit": 5950.0, "operating_expenses": 3380.0,
                    "operating_income": 2570.0, "ebitda": 3210.0, "interest_expense": 265.0, "net_profit": 1720.0, "eps": 43.0,
                    "total_assets": 22600.0, "current_assets": 8450.0, "non_current_assets": 14150.0, "inventory": 2480.0,
                    "accounts_receivable": 2290.0, "cash_and_equivalents": 2840.0, "current_liabilities": 5750.0,
                    "total_liabilities": 11200.0, "shareholders_equity": 11400.0, "total_debt": 4200.0,
                    "operating_cash_flow": 2760.0, "investing_cash_flow": -1620.0, "financing_cash_flow": -610.0,
                    "capital_expenditure": 1540.0, "free_cash_flow": 1220.0,
                },
            },
            "narrative": [
                ("Management Discussion & Analysis", "Bharat Horizon Motors Ltd. reported FY2025 revenue of INR 19,100 Crores (+13.7% YoY) and net profit of INR 1,720 Crores (+28.4% YoY). Strong EV platform adoption improved operating margin to 13.5% while total debt declined to INR 4,200 Crores."),
                ("Risk Factors", "Key operational risks include lithium-ion battery cell commodity volatility, export demand slowdown in Europe, and regulatory emission transition costs."),
                ("Independent Auditor's Report", "Statutory auditors issued a clean audit report on IndAS consolidated statements for FY2025 with emphasis on warranty provision estimates for electric vehicles."),
            ],
        },
    ]

    cat_map = {
        "revenue": ("Revenue", "income_statement"),
        "cogs": ("Cost of Goods Sold", "income_statement"),
        "gross_profit": ("Gross Profit", "income_statement"),
        "operating_expenses": ("Operating Expenses", "income_statement"),
        "operating_income": ("Operating Income", "income_statement"),
        "ebitda": ("EBITDA", "income_statement"),
        "interest_expense": ("Interest Expense", "income_statement"),
        "net_profit": ("Net Profit", "income_statement"),
        "eps": ("Earnings Per Share", "income_statement"),
        "total_assets": ("Total Assets", "balance_sheet"),
        "current_assets": ("Current Assets", "balance_sheet"),
        "non_current_assets": ("Non-current Assets", "balance_sheet"),
        "inventory": ("Inventory", "balance_sheet"),
        "accounts_receivable": ("Accounts Receivable", "balance_sheet"),
        "cash_and_equivalents": ("Cash and Cash Equivalents", "balance_sheet"),
        "current_liabilities": ("Current Liabilities", "balance_sheet"),
        "total_liabilities": ("Total Liabilities", "balance_sheet"),
        "shareholders_equity": ("Shareholders' Equity", "balance_sheet"),
        "total_debt": ("Total Debt", "balance_sheet"),
        "operating_cash_flow": ("Operating Cash Flow", "cash_flow"),
        "investing_cash_flow": ("Investing Cash Flow", "cash_flow"),
        "financing_cash_flow": ("Financing Cash Flow", "cash_flow"),
        "capital_expenditure": ("Capital Expenditure", "cash_flow"),
        "free_cash_flow": ("Free Cash Flow", "cash_flow"),
    }

    companies_created = 0
    metrics_created = 0

    for item in demo_companies:
        comp = get_or_create_company(
            db,
            user.id,
            item["name"],
            currency=item["currency"],
            ticker=item["ticker"],
            exchange=item["exchange"],
            sector=item["sector"],
            country=item["country"],
            is_demo=True,
        )
        companies_created += 1

        doc = Document(
            id=new_uuid(),
            owner_id=user.id,
            company_id=comp.id,
            original_filename=item["doc_name"],
            stored_filename=item["doc_name"],
            file_path=f"demo://{item['doc_name']}",
            file_ext="pdf",
            mime_type="application/pdf",
            file_size_bytes=245760,
            document_category="annual_report",
            detected_company_name=item["name"],
            detected_currency=item["currency"],
            detected_period_label="FY2025",
            detected_unit_scale=item["unit_scale"],
            status="completed",
            page_count=len(item["narrative"]) + 1,
            tables_detected_count=3,
            ocr_pages_count=0,
            failed_pages=[],
            processing_warnings=["Demo Workspace Dataset: clearly labelled synthetic sample statements for platform exploration."],
            is_demo=True,
            analyzed_at=datetime.now(timezone.utc),
        )
        db.add(doc)
        db.flush()

        # Store narrative pages and chunks for RAG Copilot demo queries
        for idx, (sec_title, body_txt) in enumerate(item["narrative"]):
            page_num = idx + 1
            db.add(
                DocumentPage(
                    document_id=doc.id,
                    owner_id=user.id,
                    page_number=page_num,
                    section_title=sec_title,
                    raw_text=body_txt,
                    extracted_tables=[],
                    extraction_method="native",
                    status="ok",
                )
            )
            ch = DocumentChunk(
                id=new_uuid(),
                document_id=doc.id,
                owner_id=user.id,
                company_id=comp.id,
                page_number=page_num,
                chunk_index=idx,
                section_name=sec_title,
                reporting_period="FY2025",
                chunk_type="narrative",
                content=body_txt,
                token_estimate=len(body_txt) // 4,
            )
            db.add(ch)
            db.flush()
            vec, emb_model = generate_embedding(body_txt, allow_external=False)
            db.add(
                DocumentEmbedding(
                    chunk_id=ch.id,
                    document_id=doc.id,
                    owner_id=user.id,
                    embedding_model=emb_model,
                    dimensions=len(vec),
                    vector_json=vec,
                )
            )

        # Summary table page (Page 4)
        table_lines = [f"Financial Summary ({item['currency']} in {item['unit_scale']})"]
        for p_lbl, p_metrics in item["periods"].items():
            table_lines.append(
                f"{p_lbl}: Revenue {p_metrics['revenue']}, Net Profit {p_metrics['net_profit']}, "
                f"Total Debt {p_metrics['total_debt']}, Operating Cash Flow {p_metrics['operating_cash_flow']}"
            )
        summary_text = "\n".join(table_lines)
        db.add(
            DocumentPage(
                document_id=doc.id,
                owner_id=user.id,
                page_number=4,
                section_title="Consolidated Financial Summary Table",
                raw_text=summary_text,
                extracted_tables=[],
                extraction_method="native",
                status="ok",
            )
        )
        tbl_ch = DocumentChunk(
            id=new_uuid(),
            document_id=doc.id,
            owner_id=user.id,
            company_id=comp.id,
            page_number=4,
            chunk_index=3,
            section_name="Consolidated Financial Summary Table",
            reporting_period="FY2023-FY2025",
            chunk_type="table",
            content=summary_text,
            token_estimate=len(summary_text) // 4,
        )
        db.add(tbl_ch)
        db.flush()
        t_vec, t_model = generate_embedding(summary_text, allow_external=False)
        db.add(
            DocumentEmbedding(
                chunk_id=tbl_ch.id,
                document_id=doc.id,
                owner_id=user.id,
                embedding_model=t_model,
                dimensions=len(t_vec),
                vector_json=t_vec,
            )
        )

        # Insert normalized metrics
        for p_lbl, p_metrics in item["periods"].items():
            p_obj = get_or_create_period(db, user.id, comp.id, p_lbl)
            for m_key, raw_val in p_metrics.items():
                m_name, st_cat = cat_map[m_key]
                eff_scale = "units" if m_key == "eps" else item["unit_scale"]
                norm_val, norm_mil = normalize_value(raw_val, eff_scale)
                db.add(
                    ExtractedFinancialMetric(
                        owner_id=user.id,
                        document_id=doc.id,
                        company_id=comp.id,
                        reporting_period_id=p_obj.id,
                        statement_category=st_cat,
                        metric_key=m_key,
                        metric_name=m_name,
                        period_label=p_lbl,
                        period_type="annual",
                        raw_value=raw_val,
                        currency=item["currency"],
                        unit_scale=eff_scale,
                        normalized_value=norm_val,
                        normalized_millions=norm_mil,
                        source_page=4,
                        table_reference="Consolidated Financial Summary Table",
                        source_snippet=f"{m_name}: {raw_val} {eff_scale} ({p_lbl})",
                        extraction_confidence=0.98,
                        data_origin="extracted_fact",
                        is_verified=True,
                    )
                )
                metrics_created += 1

        db.commit()
        recompute_company_analytics(db, user.id, comp.id)

    return {"companies_created": companies_created, "metrics_created": metrics_created}
