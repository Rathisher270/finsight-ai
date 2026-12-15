from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

import pymupdf as fitz  # PyMuPDF
import openpyxl
import pandas as pd
import pdfplumber
from PIL import Image
import pytesseract
from docx import Document as DocxDocument

from app.core.config import get_settings

settings = get_settings()
if settings.TESSERACT_CMD and Path(settings.TESSERACT_CMD).exists():
    pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD


@dataclass
class ExtractedPage:
    page_number: int
    section_title: str
    raw_text: str
    tables: List[Dict[str, Any]] = field(default_factory=list)
    extraction_method: str = "native"  # native | ocr | spreadsheet | docx | failed
    ocr_confidence: Optional[float] = None
    status: str = "ok"  # ok | warning | failed
    error_detail: Optional[str] = None


@dataclass
class DocumentExtractionResult:
    pages: List[ExtractedPage]
    page_count: int
    tables_detected_count: int
    ocr_pages_count: int
    failed_pages: List[Dict[str, Any]]
    warnings: List[str]
    detected_company_name: Optional[str]
    detected_currency: str
    detected_period_label: Optional[str]
    detected_unit_scale: str


UNIT_PATTERNS = [
    (r"\b(?:in\s+)?crores?\b|\b₹\s*cr\b|\binr\s*cr\b|\brs\.?\s*cr\b", "crores"),
    (r"\b(?:in\s+)?lakhs?\b|\blacs?\b", "lakhs"),
    (r"\b(?:in\s+)?billions?\b|\b\(\s*\$?\s*in\s+billions?\s*\)", "billions"),
    (r"\b(?:in\s+)?millions?\b|\b\(\s*\$?\s*in\s+millions?\s*\)", "millions"),
    (r"\b(?:in\s+)?thousands?\b|\b\(\s*in\s+000s?\s*\)", "thousands"),
]

CURRENCY_PATTERNS = [
    (r"(?:₹|INR|Rs\.?|Indian\s+Rupees)", "INR"),
    (r"(?:\$|USD|US\s+Dollars?)", "USD"),
    (r"(?:€|EUR|Euros?)", "EUR"),
    (r"(?:£|GBP|Pounds?\s+Sterling)", "GBP"),
]


def detect_unit_scale(text: str) -> str:
    sample = text[:15000].lower()
    for pattern, scale in UNIT_PATTERNS:
        if re.search(pattern, sample, flags=re.IGNORECASE):
            return scale
    return "units"


def detect_currency(text: str) -> str:
    sample = text[:15000]
    counts: Dict[str, int] = {}
    for pattern, code in CURRENCY_PATTERNS:
        matches = re.findall(pattern, sample, flags=re.IGNORECASE)
        if matches:
            counts[code] = counts.get(code, 0) + len(matches)
    if not counts:
        return "USD"
    return max(counts.items(), key=lambda kv: kv[1])[0]


def detect_period_label(text: str, filename: str = "") -> Optional[str]:
    combined = f"{filename}\n{text[:8000]}"
    # Match Q1-Q4 FY2025 or FY2025 / FY 2024-25 / Fiscal Year 2025
    q_match = re.search(r"\b(Q[1-4]\s*(?:FY)?\s*20\d{2})\b", combined, re.IGNORECASE)
    if q_match:
        return re.sub(r"\s+", " ", q_match.group(1).upper()).strip()

    fy_match = re.search(r"\b(?:FY|Fiscal\s+Year)\s*[-:]?\s*(20\d{2}(?:-\d{2,4})?)\b", combined, re.IGNORECASE)
    if fy_match:
        yr = fy_match.group(1)
        if "-" in yr:
            parts = yr.split("-")
            end_part = parts[1]
            if len(end_part) == 2:
                return f"FY20{end_part}"
            return f"FY{end_part}"
        return f"FY{yr}"

    year_match = re.search(r"\b(20[1-3]\d)\b", combined)
    if year_match:
        return f"FY{year_match.group(1)}"
    return None


def detect_company_name(text: str, filename: str = "") -> Optional[str]:
    lines = [ln.strip() for ln in text[:3000].splitlines() if ln.strip()]
    for ln in lines[:12]:
        if 3 <= len(ln) <= 80 and re.search(
            r"\b(Limited|Ltd\.?|Inc\.?|Corp\.?|Corporation|PLC|Technologies|Industries|Motors|Systems|Bank|Holdings)\b",
            ln,
            re.IGNORECASE,
        ):
            cleaned = re.sub(r"\s*(Annual Report|Financial Statements|Balance Sheet|Income Statement).*$", "", ln, flags=re.IGNORECASE).strip(" -|:")
            if len(cleaned) >= 3:
                return cleaned[:150]
    stem = Path(filename).stem.replace("_", " ").replace("-", " ").strip()
    if stem:
        cleaned = re.sub(r"\b(annual|report|financial|statement|fy\d+|20\d{2}|q[1-4])\b", "", stem, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if len(cleaned) >= 2:
            return cleaned[:120]
    return None


def infer_section_title(text: str, fallback: str) -> str:
    head = text[:1200].lower()
    section_map = [
        ("auditor", "Independent Auditor's Report"),
        ("balance sheet", "Balance Sheet"),
        ("statement of financial position", "Statement of Financial Position"),
        ("income statement", "Income Statement"),
        ("statement of profit and loss", "Statement of Profit and Loss"),
        ("statement of operations", "Statement of Operations"),
        ("cash flow", "Cash Flow Statement"),
        ("management discussion", "Management Discussion & Analysis"),
        ("risk factors", "Risk Factors"),
        ("notes to", "Notes to Financial Statements"),
    ]
    for keyword, title in section_map:
        if keyword in head:
            return title
    for line in text.splitlines():
        s = line.strip()
        if 4 <= len(s) <= 80 and not s.isdigit():
            return s
    return fallback


def _table_rows_to_markdown(rows: List[List[str]]) -> str:
    if not rows:
        return ""
    lines = []
    for row in rows:
        cells = [str(c).replace("\n", " ").strip() if c is not None else "" for c in row]
        if any(cells):
            lines.append(" | ".join(cells))
    return "\n".join(lines)


def _extract_pdf(file_path: Path) -> Tuple[List[ExtractedPage], List[str]]:
    pages: List[ExtractedPage] = []
    warnings: List[str] = []

    try:
        pdf_doc = fitz.open(str(file_path))
    except Exception as exc:
        raise ValueError(f"Unable to open PDF file (possibly corrupted or encrypted): {exc}") from exc

    plumber_doc = None
    try:
        plumber_doc = pdfplumber.open(str(file_path))
    except Exception as exc:
        warnings.append(f"pdfplumber could not open PDF for enhanced table parsing: {exc}")

    try:
        for idx in range(len(pdf_doc)):
            page_num = idx + 1
            extraction_method = "native"
            ocr_conf: Optional[float] = None
            status = "ok"
            error_detail: Optional[str] = None
            tables: List[Dict[str, Any]] = []

            try:
                fitz_page = pdf_doc[idx]
                raw_text = (fitz_page.get_text("text") or "").strip()

                # Table extraction via pdfplumber (ruled lines first, then borderless text alignment fallback)
                if plumber_doc and idx < len(plumber_doc.pages):
                    try:
                        p_page = plumber_doc.pages[idx]
                        p_tables = p_page.extract_tables() or []
                        if not p_tables:
                            p_tables = p_page.extract_tables({
                                "vertical_strategy": "text",
                                "horizontal_strategy": "text",
                                "intersection_tolerance": 5,
                            }) or []
                        for t_i, t_rows in enumerate(p_tables):
                            cleaned_rows = [
                                [str(cell).strip() if cell is not None else "" for cell in row]
                                for row in t_rows
                                if row and any(cell is not None and str(cell).strip() for cell in row)
                            ]
                            if len(cleaned_rows) >= 2 and max(len(r) for r in cleaned_rows) >= 2:
                                tables.append({
                                    "table_name": f"Page {page_num} Table {t_i + 1}",
                                    "rows": cleaned_rows,
                                    "markdown": _table_rows_to_markdown(cleaned_rows),
                                })
                    except Exception as t_exc:
                        warnings.append(f"Page {page_num}: table extraction warning ({t_exc})")
                        status = "warning"

                # OCR fallback if page looks scanned (little/no native text)
                if len(raw_text) < 40:
                    try:
                        pix = fitz_page.get_pixmap(dpi=200)
                        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                        ocr_data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
                        ocr_words = [
                            w for w, conf in zip(ocr_data.get("text", []), ocr_data.get("conf", []))
                            if str(w).strip()
                        ]
                        confs = [
                            float(c) for c in ocr_data.get("conf", [])
                            if str(c).lstrip("-").isdigit() and float(c) >= 0
                        ]
                        ocr_text = pytesseract.image_to_string(img).strip()
                        if ocr_text:
                            raw_text = ocr_text
                            extraction_method = "ocr"
                            ocr_conf = round(sum(confs) / len(confs) / 100.0, 3) if confs else 0.5
                        elif not raw_text:
                            status = "warning"
                            error_detail = "Page contained no selectable text and OCR produced no text."
                            warnings.append(f"Page {page_num}: {error_detail}")
                    except Exception as ocr_exc:
                        extraction_method = "failed" if not raw_text else "native"
                        status = "failed" if not raw_text else "warning"
                        error_detail = f"OCR failed on page {page_num}: {ocr_exc}"
                        warnings.append(error_detail)

                section_title = infer_section_title(raw_text, f"Page {page_num}")
                pages.append(
                    ExtractedPage(
                        page_number=page_num,
                        section_title=section_title,
                        raw_text=raw_text,
                        tables=tables,
                        extraction_method=extraction_method,
                        ocr_confidence=ocr_conf,
                        status=status,
                        error_detail=error_detail,
                    )
                )
            except Exception as page_exc:
                pages.append(
                    ExtractedPage(
                        page_number=page_num,
                        section_title=f"Page {page_num}",
                        raw_text="",
                        tables=[],
                        extraction_method="failed",
                        status="failed",
                        error_detail=str(page_exc),
                    )
                )
                warnings.append(f"Page {page_num} failed to extract: {page_exc}")
    finally:
        pdf_doc.close()
        if plumber_doc:
            plumber_doc.close()

    return pages, warnings


def _extract_docx(file_path: Path) -> Tuple[List[ExtractedPage], List[str]]:
    doc = DocxDocument(str(file_path))
    warnings: List[str] = []
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
    tables: List[Dict[str, Any]] = []

    for idx, tbl in enumerate(doc.tables):
        rows = []
        for r in tbl.rows:
            cells = [c.text.strip().replace("\n", " ") for c in r.cells]
            if any(cells):
                rows.append(cells)
        if rows:
            tables.append({
                "table_name": f"DOCX Table {idx + 1}",
                "rows": rows,
                "markdown": _table_rows_to_markdown(rows),
            })

    # Split into logical ~2500-char pages for citation granularity
    full_text = "\n".join(paragraphs)
    if not full_text and not tables:
        warnings.append("DOCX contained no readable text or tables.")

    pages: List[ExtractedPage] = []
    chunk_size = 2500
    text_slices = [full_text[i:i + chunk_size] for i in range(0, max(len(full_text), 1), chunk_size)]
    for i, sl in enumerate(text_slices):
        page_num = i + 1
        page_tables = tables if i == 0 else []
        pages.append(
            ExtractedPage(
                page_number=page_num,
                section_title=infer_section_title(sl, f"Section {page_num}"),
                raw_text=sl,
                tables=page_tables,
                extraction_method="docx",
                status="ok" if (sl or page_tables) else "warning",
            )
        )
    return pages, warnings


def _extract_xlsx(file_path: Path) -> Tuple[List[ExtractedPage], List[str]]:
    wb = openpyxl.load_workbook(str(file_path), data_only=True)
    pages: List[ExtractedPage] = []
    warnings: List[str] = []

    for idx, sheet_name in enumerate(wb.sheetnames):
        ws = wb[sheet_name]
        rows: List[List[str]] = []
        for row in ws.iter_rows(values_only=True):
            str_row = [str(cell).strip() if cell is not None else "" for cell in row]
            if any(str_row):
                rows.append(str_row)

        md = _table_rows_to_markdown(rows)
        table_entry = {
            "table_name": f"Sheet: {sheet_name}",
            "rows": rows,
            "markdown": md,
        } if rows else None

        pages.append(
            ExtractedPage(
                page_number=idx + 1,
                section_title=sheet_name,
                raw_text=md,
                tables=[table_entry] if table_entry else [],
                extraction_method="spreadsheet",
                status="ok" if rows else "warning",
                error_detail=None if rows else f"Worksheet '{sheet_name}' is empty.",
            )
        )
    wb.close()
    if not pages:
        warnings.append("Workbook contained no sheets.")
    return pages, warnings


def _extract_csv(file_path: Path) -> Tuple[List[ExtractedPage], List[str]]:
    warnings: List[str] = []
    try:
        df = pd.read_csv(file_path, dtype=str).fillna("")
    except UnicodeDecodeError:
        df = pd.read_csv(file_path, dtype=str, encoding="latin-1").fillna("")
        warnings.append("CSV decoded using latin-1 fallback encoding.")

    rows = [list(df.columns.astype(str))] + df.values.tolist()
    md = _table_rows_to_markdown(rows)
    page = ExtractedPage(
        page_number=1,
        section_title=file_path.stem,
        raw_text=md,
        tables=[{
            "table_name": f"CSV Table ({file_path.name})",
            "rows": rows,
            "markdown": md,
        }] if rows else [],
        extraction_method="spreadsheet",
        status="ok" if len(rows) > 1 else "warning",
    )
    return [page], warnings


def extract_document_content(file_path: str, original_filename: str) -> DocumentExtractionResult:
    path = Path(file_path)
    ext = path.suffix.lower().lstrip(".")

    if ext == "pdf":
        pages, warnings = _extract_pdf(path)
    elif ext == "docx":
        pages, warnings = _extract_docx(path)
    elif ext in {"xlsx", "xls"}:
        pages, warnings = _extract_xlsx(path)
    elif ext == "csv":
        pages, warnings = _extract_csv(path)
    else:
        raise ValueError(f"Unsupported file format: .{ext}")

    all_text = "\n\n".join(p.raw_text for p in pages if p.raw_text)
    if not all_text:
        all_text = "\n".join(
            t.get("markdown", "") for p in pages for t in p.tables
        )

    failed_pages = [
        {"page_number": p.page_number, "error": p.error_detail or "Extraction failed"}
        for p in pages if p.status == "failed"
    ]
    tables_count = sum(len(p.tables) for p in pages)
    ocr_count = sum(1 for p in pages if p.extraction_method == "ocr")

    return DocumentExtractionResult(
        pages=pages,
        page_count=len(pages),
        tables_detected_count=tables_count,
        ocr_pages_count=ocr_count,
        failed_pages=failed_pages,
        warnings=warnings,
        detected_company_name=detect_company_name(all_text, original_filename),
        detected_currency=detect_currency(all_text),
        detected_period_label=detect_period_label(all_text, original_filename),
        detected_unit_scale=detect_unit_scale(all_text),
    )
