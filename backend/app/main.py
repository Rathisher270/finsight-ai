from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import ai, auth, companies, documents, external, financial, reports, risk, users
from app.core.config import get_settings
from app.database.session import ensure_db_initialized, get_db_status, init_db

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_db()
    except Exception:
        # Error is captured in get_db_status() so /api/health remains diagnosable
        pass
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


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": f"{type(exc).__name__}: {str(exc)[:300]}"},
    )


@app.get("/health", tags=["System"])
@app.get("/api/health", tags=["System"])
def healthcheck():
    try:
        ensure_db_initialized()
    except Exception:
        pass
    db_ready, db_error = get_db_status()
    return {
        "status": "healthy" if db_ready else "degraded",
        "app": settings.APP_NAME,
        "db_backend": "postgresql" if settings.is_postgres else "sqlite",
        "db_ready": db_ready,
        "db_error": db_error,
        "llm_provider": settings.LLM_PROVIDER,
        "llm_configured": bool(settings.GEMINI_API_KEY or settings.OPENAI_API_KEY),
    }
