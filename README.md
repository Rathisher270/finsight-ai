# FinSight AI – Financial Intelligence & Investment Research Copilot

FinSight AI is a full-stack, evidence-backed financial intelligence platform built with **Next.js (TypeScript, Tailwind CSS, Recharts)** and **Python FastAPI (SQLAlchemy, PyMuPDF, pdfplumber, Tesseract OCR, Scikit-learn, ReportLab)**.

> **Important Disclaimer:** FinSight AI is a financial research and educational platform, NOT an automated investment adviser. It distinguishes between reported facts, user-verified metrics, calculated ratios, and AI interpretations, and never fabricates financial figures, exchange rates, market prices, or citations.

---

## Core Capabilities

- **Authentication & Multi-User Isolation**: Registration, JWT access/refresh tokens, active session management & revocation, forgot/reset password, profile & avatar upload, role-based access (`standard`, `analyst`, `admin`), and strict per-user data isolation.
- **Document Processing & OCR**: Supports `PDF`, `DOCX`, `XLSX`, and `CSV`. Extracts text, structured tables (`pdfplumber`), and runs `Tesseract OCR` fallback on scanned PDF pages while preserving page numbers and surfacing failed pages explicitly.
- **Metric Extraction & Unit Normalization**: Extracts Income Statement, Balance Sheet, and Cash Flow items; normalizes `units`, `thousands`, `lakhs`, `crores`, `millions`, and `billions` while keeping original reported values; never turns missing values into `0`; includes an interactive human verification/correction workflow.
- **Financial Ratio Engine**: Calculates 17 Profitability, Liquidity, Solvency, Efficiency, and Valuation ratios with formulas, input references, opening/closing balance disclosures, Simple & Professional explanations, and P/E gating on verified market price data.
- **Trend Analysis & ML Anomaly Detection**: Multi-period charts (`Recharts`), Isolation Forest (`scikit-learn`), Z-score, IQR, percentage-change, and accounting validation rules framed strictly as investigation signals with analyst review notes and CSV export.
- **RAG Financial AI Copilot**: Hybrid vector + lexical retrieval (`pgvector` on PostgreSQL / local 256-dim vector store on SQLite), configurable external LLM synthesis (Gemini / OpenAI-compatible) gated on explicit user consent, clickable `[Document Name, Page Number, Section]` citations, and anti-hallucination evidence checks.
- **Explainable Risk Intelligence**: Heuristic risk scoring across Liquidity, Debt, Profitability, Cash Flow, Revenue Stability, and Financial Reporting with documented thresholds and non-credit-rating disclaimer.
- **Company Comparison, External Provenance & Research Reports**: Multi-company benchmarking with FX/period mismatch warnings, SEC EDGAR & BSE/NSE disclosure provenance tracking, and 15-section downloadable **PDF** & **Excel** research reports.

---

## Project Structure

```text
finsight-ai/
├── backend/
│   ├── alembic/                  # Database migration scripts
│   ├── app/
│   │   ├── ai/                   # RAG Copilot & configurable LLM client
│   │   ├── anomaly_detection/    # Isolation Forest, Z-score, IQR & rule engine
│   │   ├── api/                  # FastAPI REST endpoints
│   │   ├── core/                 # Settings, JWT/bcrypt security, rate limiting
│   │   ├── database/             # SQLAlchemy engine & session management
│   │   ├── document_processing/  # PyMuPDF, pdfplumber, Tesseract OCR, DOCX/XLSX/CSV
│   │   ├── financial/            # Unit normalizer, metric extractor, 17-ratio engine
│   │   ├── models/               # Normalized 18-table SQLAlchemy ORM schema
│   │   ├── rag/                  # Semantic chunker, embeddings, hybrid retriever
│   │   ├── risk_engine/          # 6-category explainable risk scorer
│   │   ├── schemas/              # Pydantic request/response schemas
│   │   ├── services/             # Analysis pipeline, Demo seeder, PDF/Excel reports, EDGAR
│   │   └── main.py               # FastAPI entrypoint
│   ├── tests/                    # Automated pytest QA suite
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── app/                      # 18 Next.js App Router pages
│   ├── components/               # AppShell, Context, UI primitives
│   ├── lib/                      # Typed API client & TypeScript models
│   └── Dockerfile
├── docs/
│   └── ARCHITECTURE.md
├── scripts/
│   └── init_pgvector.sql
├── .env.example
└── docker-compose.yml
```

---

## Local Quickstart

### 1. Environment Configuration
Copy `.env.example` to `.env` and set `SECRET_KEY`, optional `GEMINI_API_KEY`, and `DATABASE_URL` (defaults to zero-config local SQLite; set PostgreSQL + `pgvector` URL for production).

### 2. Backend (FastAPI)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend (Next.js)
```bash
cd frontend
npm install
npm run dev
```
Open [http://localhost:3000](http://localhost:3000).

### 4. Automated Testing
```bash
cd backend
pytest -v
```

### 5. Docker Compose (PostgreSQL + pgvector + Backend + Frontend)
```bash
cp .env.example .env
docker compose up --build
```
