import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from sqlalchemy import text

from .db import SessionLocal
from .migrate import upgrade
from .routers import admin, auth_config, channels, hire, intake, reporting_public, tickets
from .seed import seed
from .services.tickets import run_escalations

log = logging.getLogger("nkabom")


async def _escalation_loop():
    while True:
        await asyncio.sleep(settings.escalation_interval_seconds)
        try:
            with SessionLocal() as db:
                counts = run_escalations(db)
            if any(counts.values()):
                log.info("Escalation run: %s", counts)
        except Exception:  # keep the loop alive; errors are logged
            log.exception("Escalation run failed")


if settings.serverless:
    # Serverless platforms may not run lifespan events, so check configuration at import time.
    settings.check_production_safety()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.check_production_safety()
    if settings.auto_migrate:
        upgrade()
    if settings.seed_demo_data:
        with SessionLocal() as db:
            seed(db)
    task = asyncio.create_task(_escalation_loop()) if settings.run_background_jobs else None
    yield
    if task:
        task.cancel()


app = FastAPI(title="Nkabom Fix — Closed-Loop Neighborhood Fix System", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"])

API = "/api"
for r in (admin.router, auth_config.router, channels.router, hire.router, intake.router, tickets.router,
          reporting_public.router):
    app.include_router(r, prefix=API)


def _database_status() -> str:
    """'ok', or a short plain reason. Never the URL, password or full error: this page is public."""
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
            db.execute(text("SELECT 1 FROM categories LIMIT 1"))
        return "ok"
    except Exception as exc:  # report a category only
        log.exception("Database check failed")
        msg = str(exc).lower()
        if "password authentication failed" in msg or "tenant or user not found" in msg:
            return "error: wrong user or password in DATABASE_URL"
        if "categories" in msg and ("does not exist" in msg or "no such table" in msg):
            return "error: tables missing (run First-time setup in GitHub Actions)"
        if any(k in msg for k in ("could not translate host", "name or service not known", "nodename nor servname",
                                  "connection refused", "timeout", "timed out", "could not connect")):
            return "error: cannot reach the database host (check host and port in DATABASE_URL)"
        if "invalid dsn" in msg or "invalid connection option" in msg or "could not parse" in msg:
            return "error: DATABASE_URL is not a valid link"
        return f"error: {type(exc).__name__} (see Vercel runtime logs)"


@app.get("/api/health", tags=["ops"])
def health():
    database = _database_status()
    return {
        "status": "ok" if database == "ok" else "degraded",
        "database": database,
        "whatsapp": settings.whatsapp_enabled,
        "sms": settings.sms_enabled,
        "email": settings.email_enabled,
        "translation": settings.translation_enabled,
        "storage": settings.storage_backend,
    }
