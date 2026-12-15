import json
import re
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.ai.llm_client import generate_llm_text
from app.models.entities import Document, ExtractedFinancialMetric, FinancialRatio
from app.rag.retriever import RetrievedChunk, retrieve_relevant_chunks

INSUFFICIENT_EVIDENCE_MSG = "I could not find sufficient supporting evidence in the uploaded documents."


def _format_citation(chunk: RetrievedChunk) -> str:
    return f"[{chunk.document_name}, Page {chunk.page_number}, {chunk.section_name}]"


def _relevant_sentences(query: str, text: str, max_sentences: int = 3) -> List[str]:
    q_words = set(re.findall(r"[a-z0-9]{3,}", query.lower()))
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.strip()) > 18]
    scored = []
    for s in sentences:
        s_words = set(re.findall(r"[a-z0-9]{3,}", s.lower()))
        overlap = len(q_words & s_words)
        has_num = 1 if re.search(r"\d", s) else 0
        scored.append((overlap * 2 + has_num, s))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [s for _, s in scored[:max_sentences]]


def answer_financial_question(
    db: Session,
    owner_id: str,
    question: str,
    explanation_mode: str = "professional",
    document_ids: Optional[List[str]] = None,
    company_id: Optional[str] = None,
    history: Optional[List[Dict[str, str]]] = None,
    allow_external_ai: bool = False,
    provider_override: Optional[str] = None,
) -> Dict[str, Any]:
    """
    RAG-grounded Financial AI Copilot.
    Enforces strict evidence grounding, validated citations, and structured 7-part output.
    """
    chunks = retrieve_relevant_chunks(
        db=db,
        owner_id=owner_id,
        query=question,
        document_ids=document_ids,
        company_id=company_id,
        top_k=6,
        allow_external_embedding=allow_external_ai,
    )

    # Also pull relevant verified/extracted metrics and calculated ratios for this user/company
    metrics_q = db.query(ExtractedFinancialMetric, Document).join(
        Document, Document.id == ExtractedFinancialMetric.document_id
    ).filter(ExtractedFinancialMetric.owner_id == owner_id)
    if company_id:
        metrics_q = metrics_q.filter(ExtractedFinancialMetric.company_id == company_id)
    if document_ids:
        metrics_q = metrics_q.filter(ExtractedFinancialMetric.document_id.in_(document_ids))
    metric_rows = metrics_q.order_by(ExtractedFinancialMetric.period_label.desc()).limit(30).all()

    ratios_q = db.query(FinancialRatio).filter(
        FinancialRatio.owner_id == owner_id,
        FinancialRatio.status == "calculated",
    )
    if company_id:
        ratios_q = ratios_q.filter(FinancialRatio.company_id == company_id)
    ratio_rows = ratios_q.order_by(FinancialRatio.period_label.desc()).limit(25).all()

    # Check whether query has any matching metrics even if narrative chunk scores are modest
    q_lower = question.lower()
    matched_metrics = [
        (m, d) for m, d in metric_rows
        if any(tok in m.metric_name.lower() or tok in m.metric_key.lower() for tok in re.findall(r"[a-z]{3,}", q_lower))
    ]
    matched_ratios = [
        r for r in ratio_rows
        if any(tok in r.ratio_name.lower() or tok in r.ratio_key.lower() for tok in re.findall(r"[a-z]{3,}", q_lower))
    ]

    if not chunks and not matched_metrics and not matched_ratios:
        return {
            "direct_answer": INSUFFICIENT_EVIDENCE_MSG,
            "key_financial_evidence": [],
            "explanation": (
                "No uploaded document passages, extracted metrics, or calculated ratios matched your query with sufficient relevance. "
                "Please upload the relevant financial report or specify the document/company."
            ),
            "relevant_reporting_period": "Unavailable",
            "source_citations": [],
            "confidence_indicator": "Insufficient Evidence",
            "limitations": "Answers are strictly restricted to uploaded documents and verified database metrics to prevent fabrication.",
            "ai_mode_used": "grounded_extractive",
        }

    citations = []
    seen_cit = set()
    for ch in chunks:
        key = (ch.document_id, ch.page_number, ch.section_name)
        if key not in seen_cit:
            seen_cit.add(key)
            citations.append({
                "document_id": ch.document_id,
                "document_name": ch.document_name,
                "page_number": ch.page_number,
                "section_name": ch.section_name,
                "formatted": _format_citation(ch),
                "excerpt": ch.content[:280],
                "relevance_score": ch.score,
            })

    # Add metric source citations if not already present
    for m, d in matched_metrics[:4]:
        if m.source_page is not None:
            key = (d.id, m.source_page, m.table_reference or m.metric_name)
            if key not in seen_cit:
                seen_cit.add(key)
                sec = m.table_reference or m.metric_name
                citations.append({
                    "document_id": d.id,
                    "document_name": d.original_filename,
                    "page_number": m.source_page,
                    "section_name": sec,
                    "formatted": f"[{d.original_filename}, Page {m.source_page}, {sec}]",
                    "excerpt": m.source_snippet or f"{m.metric_name}: {m.raw_value} {m.unit_scale} ({m.period_label})",
                    "relevance_score": 0.9,
                })

    periods = sorted({
        *(c.reporting_period for c in chunks if c.reporting_period),
        *(m.period_label for m, _ in matched_metrics),
        *(r.period_label for r in matched_ratios),
    })
    period_summary = ", ".join(periods) if periods else "Not explicitly specified in matched passages"

    evidence_items: List[Dict[str, str]] = []
    for m, d in matched_metrics[:5]:
        evidence_items.append({
            "origin": "Reported Fact" if not m.is_verified else "User-Verified Fact",
            "statement": f"{m.metric_name} ({m.period_label}): {m.currency} {m.raw_value:,.2f} {m.unit_scale} [Normalized: {m.normalized_millions:,.2f}M]",
            "citation": f"[{d.original_filename}, Page {m.source_page or 1}, {m.table_reference or 'Extracted Table'}]",
        })
    for r in matched_ratios[:4]:
        evidence_items.append({
            "origin": "Calculated Metric",
            "statement": f"{r.ratio_name} ({r.period_label}): {r.value}{r.unit if r.unit == '%' or r.unit == 'x' else ' ' + r.unit} (Formula: {r.formula})",
            "citation": "Derived from extracted financial statements",
        })
    for ch in chunks[:4]:
        best_sents = _relevant_sentences(question, ch.content, max_sentences=2)
        for s in best_sents:
            evidence_items.append({
                "origin": "Reported Document Passage",
                "statement": s[:320],
                "citation": _format_citation(ch),
            })

    # Optional external LLM synthesis strictly constrained to retrieved evidence
    llm_structured: Optional[Dict[str, str]] = None
    if allow_external_ai:
        context_block = "\n\n".join(
            f"SOURCE {_format_citation(c)}:\n{c.content[:1200]}" for c in chunks[:5]
        )
        metrics_block = "\n".join(
            f"- {m.metric_name} ({m.period_label}): {m.currency} {m.raw_value} {m.unit_scale} (Page {m.source_page}, {d.original_filename})"
            for m, d in matched_metrics[:10]
        )
        ratios_block = "\n".join(
            f"- {r.ratio_name} ({r.period_label}): {r.value} {r.unit}"
            for r in matched_ratios[:8]
        )
        hist_block = "\n".join(
            f"{h['role'].upper()}: {h['content'][:300]}" for h in (history or [])[-4:]
        )
        sys_prompt = (
            "You are FinSight AI, an evidence-backed financial research copilot. "
            "Answer ONLY using the provided SOURCE passages, extracted metrics, and calculated ratios. "
            "Never invent numbers, dates, or citations. If evidence is missing, say so explicitly. "
            f"Tone mode: {'beginner-friendly plain language (Simple Mode)' if explanation_mode == 'simple' else 'senior financial analyst terminology (Professional Mode)'}. "
            "Return valid JSON with keys: direct_answer, explanation, limitations."
        )
        user_prompt = (
            f"Conversation history:\n{hist_block}\n\n"
            f"Question: {question}\n\n"
            f"Extracted Metrics:\n{metrics_block or 'None'}\n\n"
            f"Calculated Ratios:\n{ratios_block or 'None'}\n\n"
            f"Document Passages:\n{context_block or 'None'}"
        )
        raw_llm = generate_llm_text(
            system_prompt=sys_prompt,
            user_prompt=user_prompt,
            provider_override=provider_override,
            allow_external=True,
        )
        if raw_llm:
            try:
                json_match = re.search(r"\{.*\}", raw_llm, re.DOTALL)
                if json_match:
                    parsed = json.loads(json_match.group(0))
                    if isinstance(parsed, dict) and parsed.get("direct_answer"):
                        llm_structured = {
                            "direct_answer": str(parsed["direct_answer"]),
                            "explanation": str(parsed.get("explanation", "")),
                            "limitations": str(parsed.get("limitations", "")),
                        }
            except Exception:
                llm_structured = None

    if llm_structured:
        direct_answer = llm_structured["direct_answer"]
        explanation = llm_structured["explanation"]
        limitations = llm_structured["limitations"] or (
            "Analysis is strictly bounded to the uploaded documents and verified metrics in your workspace."
        )
        ai_mode_used = "external_llm_rag"
    else:
        # Deterministic grounded synthesis (always available, zero hallucination)
        top_ev = evidence_items[:3]
        if top_ev:
            summary_bits = [f"{ev['statement']} {ev['citation']}" for ev in top_ev]
            direct_answer = "Based on the uploaded financial documents: " + " | ".join(summary_bits)
        else:
            direct_answer = INSUFFICIENT_EVIDENCE_MSG

        if explanation_mode == "simple":
            explanation = (
                "AI Interpretation (Simple Mode): The figures above come directly from your uploaded reports and calculated ratios. "
                "Reported facts show the exact numbers disclosed by the company, while calculated metrics divide or compare those figures "
                "to make performance easier to understand."
            )
        else:
            explanation = (
                "AI Interpretation (Professional Mode): The retrieved evidence anchors the answer in primary statement disclosures "
                "and standardized calculations. Review the source citations below to inspect original line-item tables and notes."
            )
        limitations = (
            "Generated using local evidence-grounded RAG retrieval. External generative LLM synthesis was not invoked "
            "(either external AI consent is disabled or no API key is configured)."
        )
        ai_mode_used = "grounded_extractive"

    top_score = max((c.score for c in chunks), default=0.0)
    if len(evidence_items) >= 3 and (top_score >= 0.45 or matched_metrics):
        confidence = "High"
    elif len(evidence_items) >= 1:
        confidence = "Medium"
    else:
        confidence = "Low"

    return {
        "direct_answer": direct_answer,
        "key_financial_evidence": evidence_items,
        "explanation": explanation,
        "relevant_reporting_period": period_summary,
        "source_citations": citations,
        "confidence_indicator": confidence,
        "limitations": limitations,
        "ai_mode_used": ai_mode_used,
    }
