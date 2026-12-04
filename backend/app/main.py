"""RefundAI — FastAPI entrypoint.

Startup: create tables, seed the synthetic CRM data (idempotent), and keep
retrying the database briefly so `docker compose up` works even if Postgres
is still starting.
"""

import logging
import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import OperationalError

from .config import settings
from .database import get_engine, init_db
from .routers import admin, customers, refunds
from .seed import seed

log = logging.getLogger(__name__)

app = FastAPI(
    title=settings.app_name,
    description=(
        "AI-powered customer support refund system. The AI recommends, a "
        "deterministic policy engine decides, and the admin dashboard shows "
        "both alongside the final outcome."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(customers.router)
app.include_router(refunds.router)
app.include_router(admin.router)


@app.on_event("startup")
def startup():
    # Wait for the database (Postgres in docker-compose can lag behind).
    for attempt in range(30):
        try:
            init_db()
            break
        except OperationalError as exc:
            log.warning("Database not ready (attempt %d/30): %s", attempt + 1, exc)
            time.sleep(2)
    else:
        log.error("Database never became ready; starting without seeding.")
        return
    try:
        inserted = seed()
        if inserted:
            log.info("Seeded %d synthetic customers", inserted)
    except Exception as exc:  # noqa: BLE001 — seeding must not kill the app
        log.warning("Seeding skipped: %s", exc)


@app.get("/api/health")
def health():
    db_ok = "ok"
    try:
        with get_engine().connect() as conn:
            conn.exec_driver_sql("SELECT 1")
    except Exception as exc:  # noqa: BLE001
        db_ok = f"error: {exc}"
    return {
        "status": "ok" if db_ok == "ok" else "degraded",
        "database": db_ok,
        "ai_mode": settings.ai_provider or "fallback",
        "ai_model": {"openai": settings.openai_model,
                     "gemini": settings.gemini_model}.get(
                         settings.ai_provider, "deterministic-fallback"),
        "version": "1.0.0",
    }


@app.get("/")
def root():
    return {
        "app": settings.app_name,
        "docs": "/docs",
        "health": "/api/health",
    }
