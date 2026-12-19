from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.rate_limit import rate_limit_dependency
from app.database.session import get_db
from app.models.entities import Company, ResearchReport, User
from app.services.report_generator import build_research_report, materialize_report_files

router = APIRouter(prefix="/api/reports", tags=["Research Reports"], dependencies=[Depends(rate_limit_dependency)])


class GenerateReportRequest(BaseModel):
    company_id: str
    title: Optional[str] = None
    period_labels: Optional[List[str]] = None
    comparison_company_ids: Optional[List[str]] = None


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: GenerateReportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        report = build_research_report(
            db=db,
            owner_id=current_user.id,
            company_id=payload.company_id,
            title=payload.title,
            period_labels=payload.period_labels,
            comparison_company_ids=payload.comparison_company_ids,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return {
        "id": report.id,
        "company_id": report.company_id,
        "title": report.title,
        "period_labels": report.period_labels,
        "sections": report.sections_json,
        "created_at": report.created_at,
    }


@router.get("")
def list_reports(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(ResearchReport, Company)
        .join(Company, Company.id == ResearchReport.company_id)
        .filter(ResearchReport.owner_id == current_user.id)
        .order_by(ResearchReport.created_at.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "company_id": r.company_id,
                "company_name": comp.name,
                "title": r.title,
                "period_labels": r.period_labels or [],
                "sections": r.sections_json or {},
                "has_pdf": bool(r.sections_json or (r.pdf_path and Path(r.pdf_path).is_file())),
                "has_excel": bool(r.sections_json or (r.excel_path and Path(r.excel_path).is_file())),
                "created_at": r.created_at,
            }
            for r, comp in rows
        ]
    }


@router.get("/{report_id}/download")
def download_report(
    report_id: str,
    format: str = Query("pdf", pattern="^(pdf|excel)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = (
        db.query(ResearchReport)
        .filter(ResearchReport.id == report_id, ResearchReport.owner_id == current_user.id)
        .first()
    )
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research report not found.")

    if format == "excel":
        p = Path(report.excel_path or "")
        if not p.is_file():
            _, p = materialize_report_files(db, report)
            report.excel_path = str(p)
            db.commit()
        return FileResponse(
            p,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=f"{report.title[:50].replace(' ', '_')}.xlsx",
        )

    p = Path(report.pdf_path or "")
    if not p.is_file():
        p, _ = materialize_report_files(db, report)
        report.pdf_path = str(p)
        db.commit()
    return FileResponse(
        p,
        media_type="application/pdf",
        filename=f"{report.title[:50].replace(' ', '_')}.pdf",
    )


@router.delete("/{report_id}")
def delete_report(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    report = (
        db.query(ResearchReport)
        .filter(ResearchReport.id == report_id, ResearchReport.owner_id == current_user.id)
        .first()
    )
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research report not found.")
    for path_str in (report.pdf_path, report.excel_path):
        if path_str:
            Path(path_str).unlink(missing_ok=True)
    db.delete(report)
    db.commit()
    return {"message": "Report deleted."}
