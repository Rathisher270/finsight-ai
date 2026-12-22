from datetime import datetime, timezone
import uuid
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.database.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=new_uuid)
    email = Column(String(255), unique=True, nullable=True, index=True)
    phone_number = Column(String(32), unique=True, nullable=True, index=True)
    username = Column(String(64), unique=True, nullable=True, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(150), nullable=False)
    role = Column(String(32), nullable=False, default="standard")  # standard | analyst | admin
    is_active = Column(Boolean, nullable=False, default=True)
    ai_consent_granted = Column(Boolean, nullable=False, default=False)
    auth_provider = Column(String(32), nullable=False, default="local")  # local | google | otp
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    profile = relationship("UserProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="owner", cascade="all, delete-orphan")
    companies = relationship("Company", back_populates="owner", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="owner", cascade="all, delete-orphan")
    reports = relationship("ResearchReport", back_populates="owner", cascade="all, delete-orphan")


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    organization = Column(String(150), nullable=True)
    job_title = Column(String(120), nullable=True)
    bio = Column(Text, nullable=True)
    avatar_url = Column(String(500), nullable=True)
    preferred_currency = Column(String(10), nullable=False, default="USD")
    explanation_mode = Column(String(20), nullable=False, default="professional")  # simple | professional
    theme_preference = Column(String(20), nullable=False, default="dark")
    llm_provider_override = Column(String(40), nullable=True)
    external_ai_consent = Column(Boolean, nullable=False, default=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="profile")


class UserSession(Base):
    __tablename__ = "user_sessions"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    refresh_token_hash = Column(String(128), nullable=False, index=True)
    user_agent = Column(String(300), nullable=True)
    ip_address = Column(String(64), nullable=True)
    is_revoked = Column(Boolean, nullable=False, default=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_active_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    user = relationship("User", back_populates="sessions")


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), nullable=False, unique=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class LoginOtpCode(Base):
    __tablename__ = "login_otp_codes"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    channel = Column(String(16), nullable=False)  # email | phone
    destination = Column(String(255), nullable=False, index=True)
    code_hash = Column(String(128), nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (
        UniqueConstraint("owner_id", "normalized_name", name="uq_company_owner_name"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    normalized_name = Column(String(200), nullable=False, index=True)
    ticker = Column(String(32), nullable=True, index=True)
    exchange = Column(String(32), nullable=True)  # NSE | BSE | NASDAQ | NYSE | etc.
    sector = Column(String(120), nullable=True)
    country = Column(String(80), nullable=True)
    default_currency = Column(String(10), nullable=False, default="USD")
    is_demo = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    owner = relationship("User", back_populates="companies")
    reporting_periods = relationship("ReportingPeriod", back_populates="company", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="company")


class ReportingPeriod(Base):
    __tablename__ = "reporting_periods"
    __table_args__ = (
        UniqueConstraint("owner_id", "company_id", "period_label", name="uq_period_owner_company_label"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(String(36), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    period_label = Column(String(40), nullable=False)  # e.g., FY2025, Q3 FY2025
    period_type = Column(String(20), nullable=False, default="annual")  # annual | quarterly
    fiscal_year = Column(Integer, nullable=True, index=True)
    fiscal_quarter = Column(Integer, nullable=True)
    start_date = Column(String(20), nullable=True)
    end_date = Column(String(20), nullable=True)
    accounting_standard = Column(String(40), nullable=True)  # IndAS | IFRS | US-GAAP
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    company = relationship("Company", back_populates="reporting_periods")


class Document(Base):
    __tablename__ = "documents"

    id = Column(String(36), primary_key=True, default=new_uuid)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(String(36), ForeignKey("companies.id", ondelete="SET NULL"), nullable=True, index=True)
    reporting_period_id = Column(String(36), ForeignKey("reporting_periods.id", ondelete="SET NULL"), nullable=True)

    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_ext = Column(String(16), nullable=False)
    mime_type = Column(String(120), nullable=True)
    file_size_bytes = Column(Integer, nullable=False)
    document_category = Column(String(60), nullable=False, default="annual_report")
    detected_company_name = Column(String(200), nullable=True)
    detected_currency = Column(String(10), nullable=True)
    detected_period_label = Column(String(40), nullable=True)
    detected_unit_scale = Column(String(32), nullable=True)

    status = Column(String(32), nullable=False, default="uploaded", index=True)  # uploaded | processing | completed | partial | failed
    page_count = Column(Integer, nullable=False, default=0)
    tables_detected_count = Column(Integer, nullable=False, default=0)
    ocr_pages_count = Column(Integer, nullable=False, default=0)
    failed_pages = Column(JSON, nullable=False, default=list)
    processing_warnings = Column(JSON, nullable=False, default=list)
    error_message = Column(Text, nullable=True)
    is_demo = Column(Boolean, nullable=False, default=False)

    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    analyzed_at = Column(DateTime(timezone=True), nullable=True)

    owner = relationship("User", back_populates="documents")
    company = relationship("Company", back_populates="documents")
    pages = relationship("DocumentPage", back_populates="document", cascade="all, delete-orphan")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")
    metrics = relationship("ExtractedFinancialMetric", back_populates="document", cascade="all, delete-orphan")


class DocumentPage(Base):
    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("document_id", "page_number", name="uq_doc_page_num"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    page_number = Column(Integer, nullable=False)
    section_title = Column(String(200), nullable=True)
    raw_text = Column(Text, nullable=False, default="")
    extracted_tables = Column(JSON, nullable=False, default=list)
    extraction_method = Column(String(32), nullable=False, default="native")  # native | ocr | spreadsheet | docx | failed
    ocr_confidence = Column(Float, nullable=True)
    status = Column(String(24), nullable=False, default="ok")  # ok | warning | failed
    error_detail = Column(Text, nullable=True)

    document = relationship("Document", back_populates="pages")


class FinancialStatement(Base):
    __tablename__ = "financial_statements"

    id = Column(String(36), primary_key=True, default=new_uuid)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(String(36), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    reporting_period_id = Column(String(36), ForeignKey("reporting_periods.id", ondelete="CASCADE"), nullable=False, index=True)
    statement_type = Column(String(40), nullable=False)  # income_statement | balance_sheet | cash_flow
    currency = Column(String(10), nullable=False, default="USD")
    unit_scale = Column(String(32), nullable=False, default="units")
    source_page = Column(Integer, nullable=True)
    table_reference = Column(String(150), nullable=True)
    line_items = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class ExtractedFinancialMetric(Base):
    __tablename__ = "extracted_financial_metrics"
    __table_args__ = (
        Index("ix_metrics_owner_company_period", "owner_id", "company_id", "period_label"),
    )

    id = Column(String(36), primary_key=True, default=new_uuid)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(String(36), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    reporting_period_id = Column(String(36), ForeignKey("reporting_periods.id", ondelete="SET NULL"), nullable=True)

    statement_category = Column(String(40), nullable=False)  # income_statement | balance_sheet | cash_flow
    metric_key = Column(String(80), nullable=False, index=True)  # canonical snake_case key
    metric_name = Column(String(120), nullable=False)
    period_label = Column(String(40), nullable=False)
    period_type = Column(String(20), nullable=False, default="annual")

    raw_value = Column(Float, nullable=True)
    currency = Column(String(10), nullable=False, default="USD")
    unit_scale = Column(String(32), nullable=False, default="units")  # units | thousands | lakhs | crores | millions | billions
    normalized_value = Column(Float, nullable=True)  # Normalized to base currency units (e.g. 1 USD or 1 INR)
    normalized_millions = Column(Float, nullable=True)  # Convenience value in millions of currency

    source_page = Column(Integer, nullable=True)
    table_reference = Column(String(200), nullable=True)
    source_snippet = Column(Text, nullable=True)
    extraction_confidence = Column(Float, nullable=False, default=0.0)
    data_origin = Column(String(32), nullable=False, default="extracted_fact")  # extracted_fact | user_verified
    is_verified = Column(Boolean, nullable=False, default=False)
    verified_by = Column(String(36), nullable=True)
    verified_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    document = relationship("Document", back_populates="metrics")


class FinancialRatio(Base):
    __tablename__ = "financial_ratios"

    id = Column(String(36), primary_key=True, default=new_uuid)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(String(36), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    reporting_period_id = Column(String(36), ForeignKey("reporting_periods.id", ondelete="SET NULL"), nullable=True)
    period_label = Column(String(40), nullable=False)

    category = Column(String(40), nullable=False)  # profitability | liquidity | solvency | efficiency | valuation
    ratio_key = Column(String(80), nullable=False, index=True)
    ratio_name = Column(String(120), nullable=False)
    value = Column(Float, nullable=True)
    unit = Column(String(20), nullable=False, default="ratio")  # % | x | ratio | currency
    formula = Column(String(300), nullable=False)
    inputs_used = Column(JSON, nullable=False, default=dict)
    missing_inputs = Column(JSON, nullable=False, default=list)
    calculation_notes = Column(Text, nullable=True)
    simple_explanation = Column(Text, nullable=False)
    professional_explanation = Column(Text, nullable=False)
    source_references = Column(JSON, nullable=False, default=list)
    status = Column(String(24), nullable=False, default="calculated")  # calculated | unavailable | partial
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class FinancialAnomaly(Base):
    __tablename__ = "financial_anomalies"

    id = Column(String(36), primary_key=True, default=new_uuid)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(String(36), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)

    title = Column(String(200), nullable=False)
    period_label = Column(String(40), nullable=False)
    metric_key = Column(String(80), nullable=False)
    metric_name = Column(String(120), nullable=False)
    actual_value = Column(Float, nullable=True)
    previous_value = Column(Float, nullable=True)
    percentage_change = Column(Float, nullable=True)
    z_score = Column(Float, nullable=True)
    detection_method = Column(String(100), nullable=False)  # isolation_forest | z_score | iqr | pct_change | rule_validation
    severity = Column(String(20), nullable=False, default="medium")  # critical | high | medium | low
    explanation = Column(Text, nullable=False)
    supporting_source = Column(JSON, nullable=False, default=dict)

    review_status = Column(String(32), nullable=False, default="open")  # open | investigated | dismissed
    reviewer_notes = Column(Text, nullable=True)
    dismiss_reason = Column(Text, nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"

    id = Column(String(36), primary_key=True, default=new_uuid)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(String(36), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    period_label = Column(String(40), nullable=False)

    risk_category = Column(String(60), nullable=False)  # liquidity | debt | profitability | cash_flow | revenue_stability | financial_reporting
    risk_level = Column(String(20), nullable=False)  # low | medium | high | critical | insufficient_data
    score = Column(Float, nullable=True)  # 0-100 heuristic score
    indicators = Column(JSON, nullable=False, default=list)
    supporting_metrics = Column(JSON, nullable=False, default=dict)
    threshold_rules = Column(JSON, nullable=False, default=dict)
    explanation = Column(Text, nullable=False)
    source_references = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String(36), primary_key=True, default=new_uuid)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(String(36), ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(255), nullable=False, default="New Financial Research Chat")
    explanation_mode = Column(String(20), nullable=False, default="professional")
    document_ids = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    owner = relationship("User", back_populates="conversations")
    messages = relationship("ChatMessage", back_populates="conversation", cascade="all, delete-orphan", order_by="ChatMessage.created_at")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(String(36), primary_key=True, default=new_uuid)
    conversation_id = Column(String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    structured_response = Column(JSON, nullable=True)
    citations = Column(JSON, nullable=False, default=list)
    evidence_coverage = Column(String(32), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    conversation = relationship("Conversation", back_populates="messages")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(String(36), primary_key=True, default=new_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(String(36), ForeignKey("companies.id", ondelete="SET NULL"), nullable=True, index=True)
    page_number = Column(Integer, nullable=False)
    chunk_index = Column(Integer, nullable=False)
    section_name = Column(String(200), nullable=False, default="Document Text")
    reporting_period = Column(String(40), nullable=True)
    chunk_type = Column(String(32), nullable=False, default="narrative")  # narrative | table | ocr
    content = Column(Text, nullable=False)
    token_estimate = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    document = relationship("Document", back_populates="chunks")
    embedding = relationship("DocumentEmbedding", back_populates="chunk", uselist=False, cascade="all, delete-orphan")


class DocumentEmbedding(Base):
    __tablename__ = "document_embeddings"

    id = Column(String(36), primary_key=True, default=new_uuid)
    chunk_id = Column(String(36), ForeignKey("document_chunks.id", ondelete="CASCADE"), unique=True, nullable=False)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    embedding_model = Column(String(80), nullable=False)
    dimensions = Column(Integer, nullable=False)
    vector_json = Column(JSON, nullable=False)  # Universal storage; mirrored to pgvector when Postgres is active
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    chunk = relationship("DocumentChunk", back_populates="embedding")


class ResearchReport(Base):
    __tablename__ = "research_reports"

    id = Column(String(36), primary_key=True, default=new_uuid)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(String(36), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    period_labels = Column(JSON, nullable=False, default=list)
    comparison_company_ids = Column(JSON, nullable=False, default=list)
    sections_json = Column(JSON, nullable=False, default=dict)
    pdf_path = Column(String(500), nullable=True)
    excel_path = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    owner = relationship("User", back_populates="reports")


class ExternalMarketData(Base):
    __tablename__ = "external_market_data"

    id = Column(String(36), primary_key=True, default=new_uuid)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(String(36), ForeignKey("companies.id", ondelete="SET NULL"), nullable=True, index=True)
    ticker = Column(String(32), nullable=False, index=True)
    provider = Column(String(60), nullable=False)  # sec_edgar | bse_nse_disclosure | alpha_vantage | manual_market_price
    source_url = Column(String(500), nullable=False)
    retrieval_date = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    reporting_period = Column(String(40), nullable=True)
    currency = Column(String(10), nullable=False, default="USD")
    data_provenance = Column(String(120), nullable=False)
    payload = Column(JSON, nullable=False, default=dict)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(80), nullable=False, index=True)
    resource_type = Column(String(60), nullable=True)
    resource_id = Column(String(64), nullable=True)
    ip_address = Column(String(64), nullable=True)
    details = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
