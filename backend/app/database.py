"""SQLAlchemy engine / session handling.

DATABASE_URL is read from the environment so the same code runs against
PostgreSQL (docker-compose) and SQLite (local dev / tests). The engine is
created lazily so tests can override the URL before first use.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import settings

Base = declarative_base()

_engine = None
_SessionLocal = None


def get_engine():
    global _engine
    if _engine is None:
        connect_args = {}
        if settings.database_url.startswith("sqlite"):
            connect_args = {"check_same_thread": False}
        _engine = create_engine(settings.database_url, connect_args=connect_args)
    return _engine


def get_sessionmaker():
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=get_engine(), autoflush=False, autocommit=False)
    return _SessionLocal


def get_db():
    """FastAPI dependency: yields a session, closes it afterwards."""
    SessionLocal = get_sessionmaker()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables (idempotent) and apply tiny additive migrations
    for columns added after a database was first created (create_all alone
    never alters an existing table)."""
    from . import models  # noqa: F401 — registers models on Base

    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    _ensure_openai_unavailable_column(engine)


def _ensure_openai_unavailable_column(engine):
    """Add refund_requests.openai_unavailable if a database predates it."""
    from sqlalchemy import inspect, text

    try:
        columns = {c["name"] for c in inspect(engine).get_columns("refund_requests")}
    except Exception:
        return
    if "openai_unavailable" in columns:
        return
    dialect = engine.dialect.name
    if dialect == "postgresql":
        ddl = ("ALTER TABLE refund_requests ADD COLUMN openai_unavailable "
               "BOOLEAN NOT NULL DEFAULT FALSE")
    else:  # SQLite
        ddl = ("ALTER TABLE refund_requests ADD COLUMN openai_unavailable "
               "BOOLEAN NOT NULL DEFAULT 0")
    with engine.begin() as conn:
        conn.execute(text(ddl))
