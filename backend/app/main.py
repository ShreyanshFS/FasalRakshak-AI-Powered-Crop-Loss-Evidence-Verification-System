"""
FasalRakshak FastAPI Application — main entry point.
Wires together: DB init, MinIO bucket setup, Redis Stream consumer, weather
monitor, CORS, and all routers.
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from sqlalchemy import text
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, reports
from app.config import settings
from app.db.init_db import init_db
from app.middleware import GlobalRateLimitMiddleware
from app.db.session import AsyncSessionLocal
from app.services.redis_client import get_redis_client
from app.services.storage_service import _get_client, ensure_bucket_exists
from app.workers.consumer import run_consumer
from app.workers.weather_monitor import run_weather_monitor

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: init DB, MinIO bucket, Redis consumer, weather monitor. Shutdown: cancel both."""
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
    app.state.consumer = consumer_task
    logger.info("Redis Stream consumer started.")

    # 4. Launch proactive weather monitor as background task — Phase 6 Task 1
    weather_monitor_task = asyncio.create_task(run_weather_monitor())
    logger.info("Weather monitor started.")

    yield

    # Shutdown
    consumer_task.cancel()
    weather_monitor_task.cancel()
    for task in (consumer_task, weather_monitor_task):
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
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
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
            await db.execute(text("SELECT 1 FROM loss_reports LIMIT 1"))
            return True

    checks = {
        "database": database(),
        "redis": get_redis_client().ping(),
        "storage": asyncio.to_thread(_get_client().bucket_exists, settings.minio_bucket_name),
    }
    results = await asyncio.gather(
        *(asyncio.wait_for(check, timeout=3) for check in checks.values()),
        return_exceptions=True,
    )
    unavailable = [name for name, result in zip(checks, results) if result is not True]
    if app.state.consumer.done():
        unavailable.append("consumer")
    return JSONResponse(
        status_code=503 if unavailable else 200,
        content={"ready": not unavailable, "unavailable": unavailable},
        headers={"Cache-Control": "no-store"},
    )
