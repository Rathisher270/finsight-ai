from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.rate_limit import rate_limit_dependency
from app.database.session import get_db
from app.models.entities import ExternalMarketData, User
from app.services.analysis_pipeline import recompute_company_analytics
from app.services.external_data import fetch_sec_edgar_company_facts, record_verified_market_data

router = APIRouter(prefix="/api/external", tags=["External Financial Data"], dependencies=[Depends(rate_limit_dependency)])


class SecEdgarRequest(BaseModel):
    ticker_or_cik: str = Field(..., min_length=1, max_length=20)
    company_id: Optional[str] = None


class ManualMarketDataRequest(BaseModel):
    company_id: Optional[str] = None
    ticker: str = Field(..., min_length=1, max_length=32)
    provider: str = Field(default="bse_nse_disclosure", max_length=60)
    source_url: str = Field(..., min_length=8, max_length=500)
    currency: str = Field(default="USD", max_length=10)
    reporting_period: str = Field(default="Current", max_length=40)
    share_price: Optional[float] = Field(default=None, gt=0)
    shares_outstanding_millions: Optional[float] = Field(default=None, gt=0)
    exchange: Optional[str] = Field(default=None, max_length=32)
    notes: Optional[str] = Field(default=None, max_length=500)


@router.get("")
def list_external_records(
    company_id: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(ExternalMarketData).filter(ExternalMarketData.owner_id == current_user.id)
    if company_id:
        q = q.filter(ExternalMarketData.company_id == company_id)
    rows = q.order_by(ExternalMarketData.retrieval_date.desc()).all()
    return {
        "items": [
            {
                "id": r.id,
                "company_id": r.company_id,
                "ticker": r.ticker,
                "provider": r.provider,
                "source_url": r.source_url,
                "retrieval_date": r.retrieval_date,
                "reporting_period": r.reporting_period,
                "currency": r.currency,
                "data_provenance": r.data_provenance,
                "payload": r.payload,
            }
            for r in rows
        ]
    }


@router.post("/sec-edgar", status_code=status.HTTP_201_CREATED)
def fetch_sec_edgar(
    payload: SecEdgarRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        rec = fetch_sec_edgar_company_facts(
            db=db,
            owner_id=current_user.id,
            company_id=payload.company_id,
            cik_or_ticker=payload.ticker_or_cik,
        )
        return {
            "id": rec.id,
            "ticker": rec.ticker,
            "source_url": rec.source_url,
            "retrieval_date": rec.retrieval_date,
            "data_provenance": rec.data_provenance,
            "payload": rec.payload,
        }
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Unable to retrieve SEC EDGAR data: {exc}",
        ) from exc


@router.post("/market-data", status_code=status.HTTP_201_CREATED)
def add_market_data(
    payload: ManualMarketDataRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = record_verified_market_data(
        db=db,
        owner_id=current_user.id,
        company_id=payload.company_id,
        ticker=payload.ticker,
        provider=payload.provider,
        source_url=payload.source_url,
        currency=payload.currency,
        reporting_period=payload.reporting_period,
        share_price=payload.share_price,
        shares_outstanding_millions=payload.shares_outstanding_millions,
        exchange=payload.exchange,
        notes=payload.notes,
    )
    if payload.company_id:
        recompute_company_analytics(db, current_user.id, payload.company_id)

    return {
        "id": rec.id,
        "ticker": rec.ticker,
        "provider": rec.provider,
        "source_url": rec.source_url,
        "retrieval_date": rec.retrieval_date,
        "data_provenance": rec.data_provenance,
        "payload": rec.payload,
    }
