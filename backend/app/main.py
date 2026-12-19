from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import ai, auth, companies, documents, external, financial, reports, risk, users
from app.core.config import get_settings
from app.database.session import init_db

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="FinSight AI – Financial Intelligence & Investment Research Copilot",
    version="1.0.0",
    description="Evidence-backed financial document analysis, ratio engine, ML anomaly detection, risk scoring, and RAG Copilot API.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(documents.router)
app.include_router(financial.router)
app.include_router(companies.router)
app.include_router(ai.router)
app.include_router(risk.router)
app.include_router(reports.router)
app.include_router(external.router)


@app.get("/health", tags=["System"])
@app.get("/api/health", tags=["System"])
def healthcheck():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "llm_provider": settings.LLM_PROVIDER,
        "llm_configured": bool(settings.GEMINI_API_KEY or settings.OPENAI_API_KEY),
    }
