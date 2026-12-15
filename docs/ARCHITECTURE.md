# FinSight AI – System Architecture & Security Notes

## 1. Database Schema (18 Normalized Entities)
- `users`, `user_profiles`, `user_sessions`, `password_reset_tokens`
- `companies`, `reporting_periods`
- `documents`, `document_pages`, `document_chunks`, `document_embeddings`
- `financial_statements`, `extracted_financial_metrics`, `financial_ratios`
- `financial_anomalies`, `risk_assessments`, `research_reports`
- `external_market_data`, `audit_logs`, `conversations`, `chat_messages`

Every user-owned table includes `owner_id` indexed and filtered in every query to enforce multi-user data isolation.

## 2. Privacy & External AI Consent
External LLM synthesis (Google Gemini or OpenAI-compatible endpoints) and external embedding calls are disabled by default until the user explicitly grants `external_ai_consent` in Registration or Settings. Without consent or API keys, FinSight AI runs in deterministic local grounded RAG mode.

## 3. Financial Calculation Integrity
- Missing values (`None`, `N/A`, `-`) are preserved as `null` and never coerced to `0`.
- Indian (`lakhs`, `crores`) and international (`thousands`, `millions`, `billions`) scales normalize accurately to base units and millions while retaining raw reported numbers.
- Valuation P/E ratio is strictly withheld unless verified external market price data and positive EPS exist.
- Heuristic risk scores carry explicit threshold definitions and non-credit-rating disclaimers.
