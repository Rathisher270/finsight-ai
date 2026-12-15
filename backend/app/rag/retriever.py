from dataclasses import dataclass
import re
from typing import List, Optional, Set
from sqlalchemy.orm import Session

from app.models.entities import Document, DocumentChunk, DocumentEmbedding
from app.rag.embeddings import cosine_similarity, generate_embedding


STOPWORDS: Set[str] = {
    "the", "is", "are", "was", "were", "what", "which", "who", "whom", "how", "why",
    "did", "does", "do", "in", "of", "for", "to", "a", "an", "and", "or", "on", "at",
    "by", "with", "from", "this", "that", "have", "has", "had", "be", "been", "company",
    "companies", "explain", "tell", "me", "about", "show", "give",
}


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: str
    document_name: str
    company_id: Optional[str]
    page_number: int
    section_name: str
    reporting_period: Optional[str]
    chunk_type: str
    content: str
    score: float


def _keyword_score(query: str, content: str) -> float:
    q_tokens = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if t not in STOPWORDS and len(t) > 1]
    if not q_tokens:
        return 0.0
    c_lower = content.lower()
    c_tokens = set(re.findall(r"[a-z0-9]+", c_lower))
    exact_hits = sum(1 for t in q_tokens if t in c_tokens)
    substr_hits = sum(0.5 for t in q_tokens if t not in c_tokens and t in c_lower)
    return min(1.0, (exact_hits + substr_hits) / max(len(q_tokens), 1))


def retrieve_relevant_chunks(
    db: Session,
    owner_id: str,
    query: str,
    document_ids: Optional[List[str]] = None,
    company_id: Optional[str] = None,
    top_k: int = 6,
    allow_external_embedding: bool = False,
) -> List[RetrievedChunk]:
    """
    Multi-user isolated hybrid retriever (vector cosine similarity + lexical term overlap).
    """
    q = (
        db.query(DocumentChunk, DocumentEmbedding, Document)
        .join(DocumentEmbedding, DocumentEmbedding.chunk_id == DocumentChunk.id)
        .join(Document, Document.id == DocumentChunk.document_id)
        .filter(DocumentChunk.owner_id == owner_id)
    )
    if document_ids:
        q = q.filter(DocumentChunk.document_id.in_(document_ids))
    if company_id:
        q = q.filter(DocumentChunk.company_id == company_id)

    rows = q.all()
    if not rows:
        return []

    query_vec, query_model = generate_embedding(query, allow_external=allow_external_embedding)
    scored: List[RetrievedChunk] = []

    for chunk, emb, doc in rows:
        vec_sim = 0.0
        if emb.embedding_model == query_model and emb.dimensions == len(query_vec):
            vec_sim = max(0.0, cosine_similarity(query_vec, emb.vector_json))
        else:
            # Cross-model fallback: compute local embedding on the fly if stored model differs
            local_q, _ = generate_embedding(query, allow_external=False)
            local_c, _ = generate_embedding(chunk.content, allow_external=False)
            vec_sim = max(0.0, cosine_similarity(local_q, local_c))

        kw_sim = _keyword_score(query, f"{chunk.section_name} {chunk.content}")
        # Hybrid score weighting lexical precision + vector similarity
        hybrid = 0.55 * kw_sim + 0.45 * vec_sim
        if chunk.chunk_type == "table" and kw_sim > 0.15:
            hybrid += 0.08

        scored.append(
            RetrievedChunk(
                chunk_id=chunk.id,
                document_id=doc.id,
                document_name=doc.original_filename,
                company_id=chunk.company_id,
                page_number=chunk.page_number,
                section_name=chunk.section_name,
                reporting_period=chunk.reporting_period or doc.detected_period_label,
                chunk_type=chunk.chunk_type,
                content=chunk.content,
                score=round(hybrid, 4),
            )
        )

    scored.sort(key=lambda c: c.score, reverse=True)
    # Filter out completely unrelated noise
    filtered = [c for c in scored if c.score >= 0.14]
    return filtered[:top_k]
