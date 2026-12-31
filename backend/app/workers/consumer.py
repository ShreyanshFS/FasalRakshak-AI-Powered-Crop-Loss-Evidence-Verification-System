"""
Redis Stream Consumer -- per ARCHITECTURE.md Decision 5-A.
Runs as a long-lived background task launched from FastAPI lifespan.

Event format published to the stream:
  {
    "loss_report_id": "<uuid>",
    "object_name": "<minio-object-key>",
    "lat": "<float>",
    "lon": "<float>",
    "drone_object_name": "<minio-object-key>",   # optional, Phase 9
  }
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta

import redis.asyncio as aioredis
from sqlalchemy import select

from app.config import settings
from app.db.session import AsyncSessionLocal
from app.models.anomaly_flag import AnomalyFlag
from app.models.case_history import CaseHistory
from app.models.evidence import Evidence
from app.models.loss_report import LossReport
from app.services.scoring_service import EvidenceChecks
from app.workers.ai_pipeline import run_ai_pipeline

logger = logging.getLogger(__name__)

BLOCK_MS = 5_000   # Block on XREADGROUP for up to 5 seconds before looping
MAX_ATTEMPTS = 3


async def _ensure_consumer_group(redis: aioredis.Redis) -> None:
    """Create stream and consumer group if they don't already exist."""
    try:
        await redis.xgroup_create(
            settings.redis_stream_name,
            settings.redis_consumer_group,
            id="0",
            mkstream=True,
        )
    except aioredis.ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


async def _process_message(redis: aioredis.Redis, msg_id: bytes, fields: dict) -> None:
    loss_report_id = uuid.UUID(fields[b"loss_report_id"].decode())
    attempt = int(fields.get(b"attempt", b"1"))
    async with AsyncSessionLocal() as db:
        report = await db.get(LossReport, loss_report_id, with_for_update=True)
        if report is not None and report.status == "submitted":
            payload = report.pending_evidence or {
                "object_name": fields[b"object_name"].decode(),
                "lat": float(fields[b"lat"]), "lon": float(fields[b"lon"]),
                "drone_object_name": fields.get(b"drone_object_name", b"").decode() or None,
            }
            if attempt == payload.get("attempt", 1):
                job = {key: value for key, value in payload.items() if key != "attempt"}
                try:
                    # Keep the row lock while rolling back partial evidence and flags.
                    async with db.begin_nested():
                        report.pending_evidence = None
                        report.next_dispatch = None
                        await run_ai_pipeline(db, report, **job)
                except Exception:
                    logger.exception("Job %s failed on attempt %s", loss_report_id, attempt)
                    await db.refresh(report)
                    if attempt < MAX_ATTEMPTS:
                        report.pending_evidence = {**job, "attempt": attempt + 1}
                        delay = timedelta(seconds=10 * 2 ** (attempt - 1))
                        report.next_dispatch = datetime.now(UTC) + delay
                    else:
                        await _manual_review(db, report, job)
                # ACK only after either the result or the next attempt is durable.
                await db.commit()

    await redis.xack(settings.redis_stream_name, settings.redis_consumer_group, msg_id)
    logger.info("Processed and ACKed event %s for report %s", msg_id, loss_report_id)


async def _manual_review(db, report, job):
    """Retain the original objects and release the claim for a human decision."""
    reason = f"Processing failed after {MAX_ATTEMPTS} attempts. Manual check needed."
    db.add(Evidence(loss_report_id=report.id, file_url=job["object_name"], evidence_type="photo",
                    latitude=job["lat"], longitude=job["lon"], captured_at=report.reported_time))
    report.drone_image_url = job.get("drone_object_name")
    report.pending_evidence = None
    report.next_dispatch = None
    if report.confidence_score is None or report.evidence_checks is not None:
        checks = EvidenceChecks()
        report.evidence_checks = checks.model_dump()
        if report.confidence_score is None:
            critical = await db.scalar(select(AnomalyFlag.id).where(
                AnomalyFlag.loss_report_id == report.id, AnomalyFlag.severity == "critical"
            ).limit(1))
            report.priority = checks.priority(bool(critical))
    report.status = "under_review"
    db.add(AnomalyFlag(loss_report_id=report.id, flag_type="processing_failed",
                       severity="warning", reason=reason))
    db.add(CaseHistory(loss_report_id=report.id, old_status="submitted",
                       new_status="under_review", remarks=reason))


async def dispatch_due_reports() -> None:
    """A short lease lets another worker recover an interrupted delivery."""
    async with AsyncSessionLocal() as db:
        now = datetime.now(UTC)
        reports = await db.scalars(
            select(LossReport).where(LossReport.next_dispatch <= now)
            .order_by(LossReport.next_dispatch).limit(10).with_for_update(skip_locked=True)
        )
        for report in reports:
            await publish_ai_event(settings.redis_url, str(report.id), **report.pending_evidence)
            report.next_dispatch = now + timedelta(minutes=2)
        await db.commit()


async def run_consumer(consumer_name: str = "worker-1") -> None:
    """
    Long-running Redis Stream consumer.
    Launched as a background task by the FastAPI lifespan.
    """
    redis: aioredis.Redis = aioredis.from_url(
        settings.redis_url,
        decode_responses=False,
        socket_timeout=None
    )

    logger.info("Redis Stream consumer '%s' started on stream '%s'",
                consumer_name, settings.redis_stream_name)

    while True:
        try:
            await _ensure_consumer_group(redis)
            await dispatch_due_reports()
            messages = await redis.xreadgroup(
                groupname=settings.redis_consumer_group,
                consumername=consumer_name,
                streams={settings.redis_stream_name: ">"},
                count=5,
                block=BLOCK_MS,
            )
            if not messages:
                continue

            for _stream, msg_list in messages:
                for msg_id, fields in msg_list:
                    try:
                        await _process_message(redis, msg_id, fields)
                    except Exception:
                        logger.exception("Failed to process message %s", msg_id)

        except asyncio.CancelledError:
            logger.info("Consumer '%s' shutting down.", consumer_name)
            break
        except Exception:
            logger.exception("Consumer error -- retrying in 3 s.")
            await asyncio.sleep(3)

    await redis.aclose()


async def publish_ai_event(
    redis_url: str,
    loss_report_id: str,
    object_name: str,
    lat: float,
    lon: float,
    drone_object_name: str | None = None,
    attempt: int = 1,
) -> None:
    """Publishes a loss_report_created event to the Redis Stream."""
    redis: aioredis.Redis = aioredis.from_url(redis_url, decode_responses=False)
    fields = {
        "loss_report_id": loss_report_id,
        "object_name": object_name,
        "attempt": str(attempt),
        "lat": str(lat),
        "lon": str(lon),
    }
    # Redis Streams rejects None field values outright, so only include
    # drone_object_name when a drone image was actually uploaded.
    if drone_object_name is not None:
        fields["drone_object_name"] = drone_object_name
    try:
        await redis.xadd(settings.redis_stream_name, fields)
    finally:
        await redis.aclose()
