from datetime import datetime, timezone
from typing import Any, Dict, Optional
import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import ExternalMarketData, new_uuid

settings = get_settings()


def fetch_sec_edgar_company_facts(
    db: Session,
    owner_id: str,
    company_id: Optional[str],
    cik_or_ticker: str,
) -> ExternalMarketData:
    """
    Fetches official SEC EDGAR submissions metadata for US-listed companies.
    Always records full provenance (source_url, retrieval_date, currency, data_provenance)
    and never merges silently with uploaded documents.
    """
    clean = cik_or_ticker.strip().upper()
    headers = {"User-Agent": settings.SEC_EDGAR_USER_AGENT}

    cik_padded = clean.zfill(10) if clean.isdigit() else None
    source_url = ""
    payload: Dict[str, Any] = {}

    with httpx.Client(timeout=15.0, headers=headers) as client:
        if not cik_padded:
            tickers_resp = client.get("https://www.sec.gov/files/company_tickers.json")
            tickers_resp.raise_for_status()
            data = tickers_resp.json()
            for entry in data.values():
                if str(entry.get("ticker", "")).upper() == clean:
                    cik_padded = str(entry["cik_str"]).zfill(10)
                    break
            if not cik_padded:
                raise ValueError(f"Ticker '{clean}' was not found in SEC EDGAR registry.")

        source_url = f"https://data.sec.gov/submissions/CIK{cik_padded}.json"
        sub_resp = client.get(source_url)
        sub_resp.raise_for_status()
        sub = sub_resp.json()
        recent = sub.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])[:15]
        dates = recent.get("filingDate", [])[:15]
        acc_nums = recent.get("accessionNumber", [])[:15]
        filings_list = [
            {"form": f, "filing_date": d, "accession_number": a}
            for f, d, a in zip(forms, dates, acc_nums)
            if f in {"10-K", "10-Q", "8-K", "20-F"}
        ]
        payload = {
            "entity_name": sub.get("name"),
            "cik": cik_padded,
            "sic_description": sub.get("sicDescription"),
            "tickers": sub.get("tickers", []),
            "exchanges": sub.get("exchanges", []),
            "recent_filings": filings_list[:10],
        }

    record = ExternalMarketData(
        id=new_uuid(),
        owner_id=owner_id,
        company_id=company_id,
        ticker=clean,
        provider="sec_edgar",
        source_url=source_url,
        retrieval_date=datetime.now(timezone.utc),
        reporting_period="Latest Filings",
        currency="USD",
        data_provenance="SEC EDGAR Official Submissions API",
        payload=payload,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def record_verified_market_data(
    db: Session,
    owner_id: str,
    company_id: Optional[str],
    ticker: str,
    provider: str,
    source_url: str,
    currency: str,
    reporting_period: str,
    share_price: Optional[float] = None,
    shares_outstanding_millions: Optional[float] = None,
    exchange: Optional[str] = None,
    notes: Optional[str] = None,
) -> ExternalMarketData:
    """
    Records user-supplied or exchange-disclosed external market data (e.g., BSE/NSE/NASDAQ)
    with mandatory provenance metadata for P/E valuation and external benchmarking.
    """
    record = ExternalMarketData(
        id=new_uuid(),
        owner_id=owner_id,
        company_id=company_id,
        ticker=ticker.upper().strip(),
        provider=provider,
        source_url=source_url,
        retrieval_date=datetime.now(timezone.utc),
        reporting_period=reporting_period,
        currency=currency.upper().strip(),
        data_provenance=f"External Market Disclosure ({provider})",
        payload={
            "share_price": share_price,
            "shares_outstanding_millions": shares_outstanding_millions,
            "exchange": exchange,
            "notes": notes,
        },
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record
