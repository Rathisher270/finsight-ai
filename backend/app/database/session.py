from typing import Generator, Optional
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.database.base import Base

settings = get_settings()

db_url = settings.sqlalchemy_database_url
if db_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
elif db_url.startswith("postgresql"):
    # Disable server-side prepared statements for PgBouncer / Supabase Transaction Pooler compatibility
    connect_args = {"prepare_threshold": None}
else:
    connect_args = {}

engine = create_engine(
    db_url,
    connect_args=connect_args,
    pool_pre_ping=True,
    future=True,
)

if db_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

_db_initialized = False
_db_init_error: Optional[str] = None


def get_db_status() -> tuple[bool, Optional[str]]:
    return _db_initialized, _db_init_error


def init_db() -> None:
    global _db_initialized, _db_init_error
    import app.models.entities  # noqa: F401
    try:
        if settings.is_postgres:
            try:
                with engine.begin() as conn:
                    conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            except Exception:
                # Non-fatal if extension is pre-installed or restricted on managed pooler
                pass
        Base.metadata.create_all(bind=engine)
        _run_safe_schema_upgrades()
        _db_initialized = True
        _db_init_error = None
    except Exception as exc:
        _db_initialized = False
        _db_init_error = f"{type(exc).__name__}: {str(exc)[:300]}"
        raise


def _run_safe_schema_upgrades() -> None:
    """Adds new user auth columns idempotently on existing SQLite/PostgreSQL databases."""
    inspector = inspect(engine)
    if "users" not in inspector.get_table_names():
        return

    existing_cols = {col["name"]: col for col in inspector.get_columns("users")}
    with engine.begin() as conn:
        if "phone_number" not in existing_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN phone_number VARCHAR(32)"))
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_phone_number ON users (phone_number)"))
        if "username" not in existing_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN username VARCHAR(64)"))
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users (username)"))
        if "auth_provider" not in existing_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN auth_provider VARCHAR(32) NOT NULL DEFAULT 'local'"))

        # Allow nullable email for phone-only or username-only registrations
        email_col = existing_cols.get("email")
        if email_col and email_col.get("nullable") is False:
            if settings.is_postgres:
                conn.execute(text("ALTER TABLE users ALTER COLUMN email DROP NOT NULL"))
            elif db_url.startswith("sqlite"):
                # Rebuild SQLite users table cleanly with nullable email
                conn.execute(text("PRAGMA foreign_keys=OFF"))
                conn.execute(text("""
                    CREATE TABLE users_migrated (
                        id VARCHAR(36) NOT NULL PRIMARY KEY,
                        email VARCHAR(255),
                        phone_number VARCHAR(32),
                        username VARCHAR(64),
                        hashed_password VARCHAR(255) NOT NULL,
                        full_name VARCHAR(150) NOT NULL,
                        role VARCHAR(32) NOT NULL,
                        is_active BOOLEAN NOT NULL,
                        ai_consent_granted BOOLEAN NOT NULL,
                        auth_provider VARCHAR(32) NOT NULL DEFAULT 'local',
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                """))
                conn.execute(text("""
                    INSERT INTO users_migrated (
                        id, email, phone_number, username, hashed_password, full_name,
                        role, is_active, ai_consent_granted, auth_provider, created_at, updated_at
                    )
                    SELECT
                        id, email, phone_number, username, hashed_password, full_name,
                        role, is_active, ai_consent_granted, auth_provider, created_at, updated_at
                    FROM users
                """))
                conn.execute(text("DROP TABLE users"))
                conn.execute(text("ALTER TABLE users_migrated RENAME TO users"))
                conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email)"))
                conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_phone_number ON users (phone_number)"))
                conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users (username)"))
                conn.execute(text("PRAGMA foreign_keys=ON"))


def ensure_db_initialized() -> None:
    if not _db_initialized:
        init_db()


def get_db() -> Generator[Session, None, None]:
    ensure_db_initialized()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
