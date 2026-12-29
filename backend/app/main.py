"""
FasalRakshak FastAPI Application — main entry point.
Wires together: DB init, MinIO bucket setup, Redis Stream consumer, weather
monitor, notification dispatch, CORS, and all routers.
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from sqlalchemy import text
from app.services.redis_client import get_redis_client
from app.services.storage_service import _get_client
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, reports
from app.config import settings
from app.db.init_db import init_db
from app.db.session import AsyncSessionLocal
from app.middleware import GlobalRateLimitMiddleware
from app.services.notification_dispatch_service import dispatch_pending_notifications
from app.services.storage_service import ensure_bucket_exists
from app.workers.consumer import run_consumer
from app.workers.weather_monitor import run_weather_monitor

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def run_notification_dispatch(poll_interval: int | None = None):
    """
    Background loop: every `poll_interval` seconds (defaults to
    settings.notification_dispatch_poll_interval_seconds), open a DB
    session and run one pass of dispatch_pending_notifications(). Mirrors
    the retry-by-requery pattern already used by weather_monitor /
    draft_claim_service — a failed row just gets picked up again next cycle.
    """
    interval = poll_interval if poll_interval is not None else settings.notification_dispatch_poll_interval_seconds
    while True:
        try:
            async with AsyncSessionLocal() as db:
                dispatched = await dispatch_pending_notifications(db)
                if dispatched:
                    logger.info("Notification dispatch cycle: %d sent.", dispatched)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Notification dispatch cycle failed — will retry next interval.")
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: init DB, MinIO bucket, Redis consumer, weather monitor, notification dispatch. Shutdown: cancel all."""
    logger.info("FasalRakshak API starting up...")

    # 1. Create PostgreSQL tables + extensions
    await init_db()
    logger.info("Database initialised.")

    # 2. Ensure MinIO bucket exists
    try:
        ensure_bucket_exists()
        logger.info("MinIO bucket '%s' ready.", settings.minio_bucket_name)
    except Exception as exc:
        logger.warning("MinIO not reachable at startup: %s — continuing.", exc)

    # 3. Launch Redis Stream consumer as background task
    consumer_task = asyncio.create_task(run_consumer("worker-1"))
    logger.info("Redis Stream consumer started.")

    # 4. Launch proactive weather monitor as background task — Phase 6 Task 1
    weather_monitor_task = asyncio.create_task(run_weather_monitor())
    logger.info("Weather monitor started.")

    # 5. Launch Pradhan notification dispatch as background task — Phase D.3
    notification_dispatch_task = asyncio.create_task(run_notification_dispatch())
    logger.info("Notification dispatch worker started.")

    yield

    # Shutdown
    consumer_task.cancel()
    weather_monitor_task.cancel()
    notification_dispatch_task.cancel()
    for task in (consumer_task, weather_monitor_task, notification_dispatch_task):
        try:
            await task
        except asyncio.CancelledError:
            pass
    logger.info("FasalRakshak API shut down cleanly.")


app = FastAPI(
    title="FasalRakshak AI API",
    description=(
        "AI-Powered Crop Loss Evidence & Verification Platform. "
        "Built for Smart India Hackathon 2026."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# ── Rate limiting (5.3.5) — added BEFORE CORS so CORS ends up outermost and
# still wraps 429 responses with the right headers. ─────────────────────────
app.add_middleware(GlobalRateLimitMiddleware)

# ── CORS — allow Next.js frontend (dev + prod) ───────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Global exception handler matching ERROR_HANDLING.md payload format ────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    from datetime import UTC, datetime
    logger.exception("Unhandled exception on %s %s", request.method, request.url)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "status": "error",
            "error_code": "ERR_INTERNAL_SERVER",
            "message": "An unexpected error occurred. Please try again.",
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )


# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(auth.router, prefix="/api")
app.include_router(reports.router, prefix="/api")


@app.get("/", tags=["Health"])
async def health_check():
    return {"status": "online", "service": "FasalRakshak AI API", "version": "1.0.0"}


@app.get("/ready", tags=["Health"])
async def readiness():
    async def database():
        async with AsyncSessionLocal() as db:
            await db.execute(text("SELECT 1 FROM users LIMIT 1"))
            return True

    checks = await asyncio.gather(
        asyncio.wait_for(database(), 3),
        asyncio.wait_for(get_redis_client().ping(), 3),
        asyncio.wait_for(asyncio.to_thread(_get_client().bucket_exists, settings.minio_bucket_name), 3),
        return_exceptions=True,
    )
    unavailable = [name for name, ok in zip(("database", "redis", "storage"), checks) if ok is not True]
    return JSONResponse(
        status_code=503 if unavailable else 200,
        content={"ready": not unavailable, "unavailable": unavailable},
    )
