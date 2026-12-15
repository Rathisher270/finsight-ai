from pathlib import Path
from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, log_audit
from app.core.config import get_settings
from app.core.rate_limit import rate_limit_dependency
from app.database.session import get_db
from app.models.entities import Document, DocumentPage, ExtractedFinancialMetric, User, new_uuid
from app.services.analysis_pipeline import recompute_company_analytics, run_document_analysis_pipeline

router = APIRouter(prefix="/api/documents", tags=["Documents"], dependencies=[Depends(rate_limit_dependency)])
settings = get_settings()

ALLOWED_EXTENSIONS = {"pdf", "docx", "xlsx", "csv"}


def _serialize_doc(doc: Document) -> dict:
    return {
        "id": doc.id,
        "company_id": doc.company_id,
        "original_filename": doc.original_filename,
        "file_ext": doc.file_ext,
        "file_size_bytes": doc.file_size_bytes,
        "document_category": doc.document_category,
        "detected_company_name": doc.detected_company_name,
        "detected_currency": doc.detected_currency,
        "detected_period_label": doc.detected_period_label,
        "detected_unit_scale": doc.detected_unit_scale,
        "status": doc.status,
        "page_count": doc.page_count,
        "tables_detected_count": doc.tables_detected_count,
        "ocr_pages_count": doc.ocr_pages_count,
        "failed_pages": doc.failed_pages or [],
        "processing_warnings": doc.processing_warnings or [],
        "error_message": doc.error_message,
        "is_demo": doc.is_demo,
        "created_at": doc.created_at,
        "analyzed_at": doc.analyzed_at,
    }


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_documents(
    request: Request,
    files: List[UploadFile] = File(...),
    document_category: str = Form("annual_report"),
    company_name: Optional[str] = Form(None),
    period_label: Optional[str] = Form(None),
    currency: Optional[str] = Form(None),
    auto_analyze: bool = Form(True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No files provided.")

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    user_dir = Path(settings.UPLOAD_DIR) / current_user.id
    user_dir.mkdir(parents=True, exist_ok=True)

    results = []
    for upload in files:
        orig_name = Path(upload.filename or "document").name
        ext = Path(orig_name).suffix.lower().lstrip(".")
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file format '.{ext}' for '{orig_name}'. Allowed: PDF, DOCX, XLSX, CSV.",
            )

        content = await upload.read()
        if not content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File '{orig_name}' is empty.",
            )
        if len(content) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File '{orig_name}' exceeds {settings.MAX_UPLOAD_SIZE_MB} MB limit.",
            )

        doc_id = new_uuid()
        stored_name = f"{doc_id}_{uuid.uuid4().hex[:6]}.{ext}"
        dest_path = (user_dir / stored_name).resolve()
        dest_path.write_bytes(content)

        doc = Document(
            id=doc_id,
            owner_id=current_user.id,
            original_filename=orig_name,
            stored_filename=stored_name,
            file_path=str(dest_path),
            file_ext=ext,
            mime_type=upload.content_type,
            file_size_bytes=len(content),
            document_category=document_category,
            status="uploaded",
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

        if auto_analyze:
            try:
                doc = run_document_analysis_pipeline(
                    db,
                    doc,
                    current_user,
                    company_name_override=company_name,
                    period_override=period_label,
                    currency_override=currency,
                )
            except Exception as exc:
                # Never silently ignore failed extraction; return document with failed status & message
                db.refresh(doc)
                log_audit(
                    db,
                    action="document.analyze_failed",
                    user_id=current_user.id,
                    resource_type="document",
                    resource_id=doc.id,
                    ip_address=get_client_ip(request),
                    details={"error": str(exc)},
                )

        log_audit(
            db,
            action="document.upload",
            user_id=current_user.id,
            resource_type="document",
            resource_id=doc.id,
            ip_address=get_client_ip(request),
            details={"filename": orig_name, "status": doc.status},
        )
        results.append(_serialize_doc(doc))

    return {"documents": results, "count": len(results)}


@router.get("")
def list_documents(
    search: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Document).filter(Document.owner_id == current_user.id)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            (Document.original_filename.ilike(like))
            | (Document.detected_company_name.ilike(like))
            | (Document.detected_period_label.ilike(like))
        )
    if category and category != "all":
        q = q.filter(Document.document_category == category)
    if status_filter and status_filter != "all":
        q = q.filter(Document.status == status_filter)

    docs = q.order_by(Document.created_at.desc()).all()
    return {"items": [_serialize_doc(d) for d in docs], "total": len(docs)}


@router.get("/{document_id}")
def get_document_detail(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id, Document.owner_id == current_user.id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    pages = (
        db.query(DocumentPage)
        .filter(DocumentPage.document_id == doc.id, DocumentPage.owner_id == current_user.id)
        .order_by(DocumentPage.page_number.asc())
        .all()
    )
    metrics = (
        db.query(ExtractedFinancialMetric)
        .filter(ExtractedFinancialMetric.document_id == doc.id, ExtractedFinancialMetric.owner_id == current_user.id)
        .order_by(ExtractedFinancialMetric.statement_category, ExtractedFinancialMetric.metric_name)
        .all()
    )

    return {
        "document": _serialize_doc(doc),
        "pages": [
            {
                "id": p.id,
                "page_number": p.page_number,
                "section_title": p.section_title,
                "raw_text": p.raw_text,
                "extracted_tables": p.extracted_tables or [],
                "extraction_method": p.extraction_method,
                "ocr_confidence": p.ocr_confidence,
                "status": p.status,
                "error_detail": p.error_detail,
            }
            for p in pages
        ],
        "metrics": [
            {
                "id": m.id,
                "statement_category": m.statement_category,
                "metric_key": m.metric_key,
                "metric_name": m.metric_name,
                "period_label": m.period_label,
                "raw_value": m.raw_value,
                "currency": m.currency,
                "unit_scale": m.unit_scale,
                "normalized_value": m.normalized_value,
                "normalized_millions": m.normalized_millions,
                "source_page": m.source_page,
                "table_reference": m.table_reference,
                "extraction_confidence": m.extraction_confidence,
                "is_verified": m.is_verified,
            }
            for m in metrics
        ],
    }


@router.post("/{document_id}/analyze")
def analyze_document(
    document_id: str,
    company_name: Optional[str] = Query(None),
    period_label: Optional[str] = Query(None),
    currency: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id, Document.owner_id == current_user.id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if doc.is_demo:
        return {"document": _serialize_doc(doc), "message": "Demo document is pre-analyzed."}

    try:
        doc = run_document_analysis_pipeline(
            db,
            doc,
            current_user,
            company_name_override=company_name,
            period_override=period_label,
            currency_override=currency,
        )
        return {"document": _serialize_doc(doc)}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Document analysis failed: {exc}",
        ) from exc


@router.get("/{document_id}/file")
def download_document_file(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id, Document.owner_id == current_user.id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if doc.is_demo or doc.file_path.startswith("demo://"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Demo documents use virtual synthetic pages.")
    p = Path(doc.file_path).resolve()
    if not p.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored file not found on disk.")
    return FileResponse(p, filename=doc.original_filename)


@router.delete("/{document_id}")
def delete_document(
    document_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id, Document.owner_id == current_user.id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    company_id = doc.company_id
    if not doc.is_demo and not doc.file_path.startswith("demo://"):
        p = Path(doc.file_path)
        if p.is_file():
            p.unlink(missing_ok=True)

    db.delete(doc)
    db.commit()

    if company_id:
        recompute_company_analytics(db, current_user.id, company_id)

    log_audit(
        db,
        action="document.delete",
        user_id=current_user.id,
        resource_type="document",
        resource_id=document_id,
        ip_address=get_client_ip(request),
    )
    return {"message": "Document deleted successfully."}
