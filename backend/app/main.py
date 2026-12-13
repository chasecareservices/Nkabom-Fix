import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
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


@app.get("/api/health", tags=["ops"])
def health():
    return {
        "status": "ok",
        "whatsapp": settings.whatsapp_enabled,
        "translation": settings.translation_enabled,
        "storage": settings.storage_backend,
    }
