from dataclasses import dataclass
from typing import List, Optional
from app.document_processing.extractor import ExtractedPage


@dataclass
class ChunkPayload:
    page_number: int
    chunk_index: int
    section_name: str
    reporting_period: Optional[str]
    chunk_type: str  # narrative | table | ocr
    content: str
    token_estimate: int


def chunk_extracted_pages(
    pages: List[ExtractedPage],
    reporting_period: Optional[str] = None,
    max_chars: int = 1100,
    overlap_chars: int = 150,
) -> List[ChunkPayload]:
    chunks: List[ChunkPayload] = []
    chunk_idx = 0

    for page in pages:
        # 1. Chunk narrative / OCR text on the page
        text = (page.raw_text or "").strip()
        if text:
            paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
            if len(paragraphs) <= 1:
                paragraphs = [p.strip() for p in text.splitlines() if p.strip()]

            buffer = ""
            for para in paragraphs:
                if len(buffer) + len(para) + 1 <= max_chars:
                    buffer = f"{buffer}\n{para}".strip() if buffer else para
                else:
                    if buffer:
                        chunks.append(
                            ChunkPayload(
                                page_number=page.page_number,
                                chunk_index=chunk_idx,
                                section_name=page.section_title,
                                reporting_period=reporting_period,
                                chunk_type="ocr" if page.extraction_method == "ocr" else "narrative",
                                content=buffer,
                                token_estimate=max(1, len(buffer) // 4),
                            )
                        )
                        chunk_idx += 1
                        tail = buffer[-overlap_chars:] if len(buffer) > overlap_chars else buffer
                        buffer = f"{tail}\n{para}".strip() if len(para) < max_chars else para[:max_chars]
                    else:
                        # Single long paragraph split by window
                        start = 0
                        while start < len(para):
                            slice_txt = para[start:start + max_chars]
                            chunks.append(
                                ChunkPayload(
                                    page_number=page.page_number,
                                    chunk_index=chunk_idx,
                                    section_name=page.section_title,
                                    reporting_period=reporting_period,
                                    chunk_type="ocr" if page.extraction_method == "ocr" else "narrative",
                                    content=slice_txt,
                                    token_estimate=max(1, len(slice_txt) // 4),
                                )
                            )
                            chunk_idx += 1
                            start += max_chars - overlap_chars
                        buffer = ""
            if buffer:
                chunks.append(
                    ChunkPayload(
                        page_number=page.page_number,
                        chunk_index=chunk_idx,
                        section_name=page.section_title,
                        reporting_period=reporting_period,
                        chunk_type="ocr" if page.extraction_method == "ocr" else "narrative",
                        content=buffer,
                        token_estimate=max(1, len(buffer) // 4),
                    )
                )
                chunk_idx += 1

        # 2. Store each structured table as its own citation-ready chunk
        for tbl in page.tables:
            md = (tbl.get("markdown") or "").strip()
            if not md:
                continue
            tbl_name = tbl.get("table_name") or f"Page {page.page_number} Table"
            chunks.append(
                ChunkPayload(
                    page_number=page.page_number,
                    chunk_index=chunk_idx,
                    section_name=tbl_name,
                    reporting_period=reporting_period,
                    chunk_type="table",
                    content=f"[{tbl_name}]\n{md[:2500]}",
                    token_estimate=max(1, len(md[:2500]) // 4),
                )
            )
            chunk_idx += 1

    return chunks
