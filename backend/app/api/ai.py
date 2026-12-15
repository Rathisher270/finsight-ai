from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.copilot import answer_financial_question
from app.api.deps import get_current_user
from app.core.rate_limit import rate_limit_dependency
from app.database.session import get_db
from app.models.entities import ChatMessage, Conversation, User, UserProfile, new_uuid

router = APIRouter(prefix="/api/ai", tags=["AI Copilot"], dependencies=[Depends(rate_limit_dependency)])


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=2000)
    conversation_id: Optional[str] = None
    company_id: Optional[str] = None
    document_ids: Optional[List[str]] = None
    explanation_mode: Optional[str] = Field(default=None, pattern="^(simple|professional)$")


@router.post("/chat")
def chat_with_copilot(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first()
    mode = payload.explanation_mode or (profile.explanation_mode if profile else "professional")
    allow_external = bool(profile.external_ai_consent) if profile else current_user.ai_consent_granted
    provider_override = profile.llm_provider_override if profile else None

    conv: Optional[Conversation] = None
    if payload.conversation_id:
        conv = (
            db.query(Conversation)
            .filter(Conversation.id == payload.conversation_id, Conversation.owner_id == current_user.id)
            .first()
        )
        if not conv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    else:
        title_snippet = payload.message.strip()[:72]
        conv = Conversation(
            id=new_uuid(),
            owner_id=current_user.id,
            company_id=payload.company_id,
            title=title_snippet,
            explanation_mode=mode,
            document_ids=payload.document_ids or [],
        )
        db.add(conv)
        db.flush()

    # Fetch recent messages for conversation context
    prior_msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv.id, ChatMessage.owner_id == current_user.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in prior_msgs[-6:]]

    user_msg = ChatMessage(
        id=new_uuid(),
        conversation_id=conv.id,
        owner_id=current_user.id,
        role="user",
        content=payload.message.strip(),
        citations=[],
    )
    db.add(user_msg)
    db.flush()

    doc_ids = payload.document_ids if payload.document_ids is not None else (conv.document_ids or None)
    comp_id = payload.company_id or conv.company_id

    structured = answer_financial_question(
        db=db,
        owner_id=current_user.id,
        question=payload.message.strip(),
        explanation_mode=mode,
        document_ids=doc_ids or None,
        company_id=comp_id,
        history=history,
        allow_external_ai=allow_external,
        provider_override=provider_override,
    )

    assistant_msg = ChatMessage(
        id=new_uuid(),
        conversation_id=conv.id,
        owner_id=current_user.id,
        role="assistant",
        content=structured["direct_answer"],
        structured_response=structured,
        citations=structured["source_citations"],
        evidence_coverage=structured["confidence_indicator"],
    )
    db.add(assistant_msg)
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()

    return {
        "conversation_id": conv.id,
        "message_id": assistant_msg.id,
        "response": structured,
    }


@router.get("/conversations")
def list_conversations(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    convs = (
        db.query(Conversation)
        .filter(Conversation.owner_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": c.id,
                "title": c.title,
                "company_id": c.company_id,
                "explanation_mode": c.explanation_mode,
                "created_at": c.created_at,
                "updated_at": c.updated_at,
            }
            for c in convs
        ]
    }


@router.get("/conversations/{conversation_id}")
def get_conversation_detail(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.owner_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv.id, ChatMessage.owner_id == current_user.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    return {
        "conversation": {
            "id": conv.id,
            "title": conv.title,
            "company_id": conv.company_id,
            "explanation_mode": conv.explanation_mode,
            "created_at": conv.created_at,
            "updated_at": conv.updated_at,
        },
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "structured_response": m.structured_response,
                "citations": m.citations or [],
                "evidence_coverage": m.evidence_coverage,
                "created_at": m.created_at,
            }
            for m in msgs
        ],
    }


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.owner_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"message": "Conversation deleted."}
