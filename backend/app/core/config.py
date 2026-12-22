from functools import lru_cache
import os
from pathlib import Path
import tempfile
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent.parent
IS_VERCEL = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))
TEMP_ROOT = Path(tempfile.gettempdir()) / "finsight_ai"
DEFAULT_STORAGE_ROOT = TEMP_ROOT if IS_VERCEL else BASE_DIR


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(BASE_DIR / ".env"), str(BASE_DIR.parent / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "FinSight AI"
    APP_ENV: str = "production" if IS_VERCEL else "development"
    DEBUG: bool = not IS_VERCEL
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    SECRET_KEY: str = "finsight-dev-secret-key-change-in-production-32bytes"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    DATABASE_URL: str = f"sqlite:///{(DEFAULT_STORAGE_ROOT / 'finsight_ai.db').as_posix()}"

    @property
    def sqlalchemy_database_url(self) -> str:
        url = self.DATABASE_URL.strip()
        if IS_VERCEL and url.startswith("sqlite:///./"):
            return f"sqlite:///{(TEMP_ROOT / 'finsight_ai.db').as_posix()}"
        if url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://") and "+psycopg" not in url:
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        if url.startswith("postgresql+psycopg://") and "sslmode=" not in url and "localhost" not in url and "127.0.0.1" not in url:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}sslmode=require"
        return url

    UPLOAD_DIR: str = str(DEFAULT_STORAGE_ROOT / "uploads")
    REPORTS_DIR: str = str(DEFAULT_STORAGE_ROOT / "reports_out")
    MAX_UPLOAD_SIZE_MB: int = 50

    TESSERACT_CMD: str = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

    LLM_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_EMBEDDING_MODEL: str = "text-embedding-004"

    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"

    VECTOR_STORE_BACKEND: str = "auto"

    SEC_EDGAR_USER_AGENT: str = "FinSightAI ResearchPlatform contact@example.com"
    ALPHA_VANTAGE_API_KEY: str = ""

    RATE_LIMIT_PER_MINUTE: int = 120

    # Optional External Auth & OTP Delivery Providers
    GOOGLE_CLIENT_ID: str = ""
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_FROM_NUMBER: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        for env_key in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
            host = os.environ.get(env_key, "").strip()
            if host:
                url = host if host.startswith("http") else f"https://{host}"
                if url not in origins:
                    origins.append(url)
        return origins

    @property
    def is_postgres(self) -> bool:
        return self.sqlalchemy_database_url.startswith("postgresql")


def _ensure_writable_dir(configured: str, fallback_name: str) -> str:
    candidate = Path(configured)
    if IS_VERCEL and not str(candidate).startswith(str(TEMP_ROOT)):
        candidate = TEMP_ROOT / fallback_name
    try:
        candidate.mkdir(parents=True, exist_ok=True)
        return str(candidate)
    except OSError:
        fallback = TEMP_ROOT / fallback_name
        fallback.mkdir(parents=True, exist_ok=True)
        return str(fallback)


@lru_cache()
def get_settings() -> Settings:
    settings = Settings()
    settings.UPLOAD_DIR = _ensure_writable_dir(settings.UPLOAD_DIR, "uploads")
    settings.REPORTS_DIR = _ensure_writable_dir(settings.REPORTS_DIR, "reports_out")
    return settings
