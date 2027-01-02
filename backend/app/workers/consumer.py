"""
Redis Stream Consumer — per ARCHITECTURE.md Decision 5-A.
Runs as a long-lived background task launched from FastAPI lifespan.

Event format published to the stream:
  {
    "loss_report_id": "<uuid>",
    "object_name": "<minio-object-key>",
    "lat": "<float>",
    "lon": "<float>",
  }

A claim must never get stuck in "submitted", because officials cannot decide on it there:
  - A failed message stays pending and is retried after settings.ai_retry_idle_ms.
  - After settings.ai_max_attempts the claim goes to an official for manual review.
  - When the queue is empty, claims whose event was never published are queued again.
"""
from __future__ import annotations

import asyncio
import logging
import uuid

import redis.asyncio as aioredis
from sqlalchemy import select

from app.config import settings
from app.db.session import AsyncSessionLocal
from app.models.anomaly_flag import AnomalyFlag
from app.models.case_history import CaseHistory
from app.models.evidence import Evidence
from app.models.loss_report import LossReport
from app.services.storage_service import object_name_from_url
from app.workers.ai_pipeline import run_ai_pipeline

logger = logging.getLogger(__name__)

BLOCK_MS = min(5_000, settings.ai_retry_idle_ms)  # how long to wait for new messages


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


async def _process_message(fields: dict) -> None:
    loss_report_id = uuid.UUID(fields[b"loss_report_id"].decode())
    object_name = fields[b"object_name"].decode()
    lat = float(fields[b"lat"].decode())
    lon = float(fields[b"lon"].decode())

    async with AsyncSessionLocal() as db:
        report = await db.get(LossReport, loss_report_id)
        if report is None:
            logger.error("LossReport %s not found; skipping.", loss_report_id)
        elif report.status != "submitted":
            logger.info("LossReport %s was already processed; skipping.", loss_report_id)
        else:
            await run_ai_pipeline(db, report, object_name, lat, lon)


async def _send_to_manual_review(loss_report_id: uuid.UUID) -> None:
    """Automated checks could not finish, so let an official decide without them."""
    async with AsyncSessionLocal() as db:
        report = await db.get(LossReport, loss_report_id, with_for_update=True)
        if report is None or report.status != "submitted":
            return
        reason = (
            "Automated checks could not be completed. Photo quality, duplicate photos and "
            "weather were not checked, so review this claim by hand."
        )
        report.status = "under_review"
        report.priority = "high"
        db.add(AnomalyFlag(loss_report_id=report.id, flag_type="processing_failed",
                           severity="warning", reason=reason))
        db.add(CaseHistory(loss_report_id=report.id, old_status="submitted",
                           new_status="under_review", remarks=reason))
        await db.commit()


async def _handle(redis: aioredis.Redis, msg_id: bytes, fields: dict, attempt: int) -> None:
    """Process one message. On failure it stays pending, so a later loop retries it."""
    try:
        if attempt <= settings.ai_max_attempts:
            try:
                await _process_message(fields)
            except Exception:
                logger.exception("Attempt %d failed for message %s", attempt, msg_id)
                if attempt < settings.ai_max_attempts:
                    return
                await _send_to_manual_review(uuid.UUID(fields[b"loss_report_id"].decode()))
        else:
            await _send_to_manual_review(uuid.UUID(fields[b"loss_report_id"].decode()))
        await redis.xack(settings.redis_stream_name, settings.redis_consumer_group, msg_id)
    except Exception:
        logger.exception("Could not finish message %s; it stays queued.", msg_id)


async def _retry_pending(redis: aioredis.Redis, consumer_name: str) -> None:
    """Retry messages that failed, or were interrupted by a restart."""
    stream, group = settings.redis_stream_name, settings.redis_consumer_group
    claimed = (await redis.xautoclaim(
        stream, group, consumer_name, min_idle_time=settings.ai_retry_idle_ms, count=5,
    ))[1]
    for msg_id, fields in claimed:
        pending = await redis.xpending_range(stream, group, min=msg_id, max=msg_id, count=1)
        if pending:
            await _handle(redis, msg_id, fields, attempt=pending[0]["times_delivered"])


async def _requeue_lost_claims(redis: aioredis.Redis) -> None:
    """
    Called when nothing is waiting in the queue: any claim still "submitted" lost its
    event, for example because Redis was down. A repeat event is harmless, since
    processing skips claims that are no longer "submitted".
    """
    summary = await redis.xpending(settings.redis_stream_name, settings.redis_consumer_group)
    if summary["pending"]:
        return
    async with AsyncSessionLocal() as db:
        lost = (await db.execute(
            select(LossReport.id, Evidence.file_url, Evidence.latitude, Evidence.longitude)
            .outerjoin(Evidence, Evidence.loss_report_id == LossReport.id)
            .where(LossReport.status == "submitted")
            .limit(50)
        )).all()
    for report_id, file_url, lat, lon in lost:
        logger.warning("Claim %s had no queued event.", report_id)
        if file_url is None:
            await _send_to_manual_review(report_id)
        else:
            await _publish(redis, str(report_id), object_name_from_url(file_url), lat, lon)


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
    await _ensure_consumer_group(redis)

    logger.info("Redis Stream consumer '%s' started on stream '%s'",
                consumer_name, settings.redis_stream_name)

    while True:
        try:
            messages = await redis.xreadgroup(
                groupname=settings.redis_consumer_group,
                consumername=consumer_name,
                streams={settings.redis_stream_name: ">"},
                count=5,
                block=BLOCK_MS,
            )
            for _stream, msg_list in messages or []:
                for msg_id, fields in msg_list:
                    await _handle(redis, msg_id, fields, attempt=1)

            await _retry_pending(redis, consumer_name)
            if not messages:
                await _requeue_lost_claims(redis)

        except asyncio.CancelledError:
            logger.info("Consumer '%s' shutting down.", consumer_name)
            break
        except Exception:
            logger.exception("Consumer error — retrying in 3 s.")
            await asyncio.sleep(3)

    await redis.aclose()


async def _publish(
    redis: aioredis.Redis, loss_report_id: str, object_name: str, lat: float, lon: float
) -> None:
    await redis.xadd(settings.redis_stream_name, {
        "loss_report_id": loss_report_id,
        "object_name": object_name,
        "lat": str(lat),
        "lon": str(lon),
    })


async def publish_ai_event(
    redis_url: str,
    loss_report_id: str,
    object_name: str,
    lat: float,
    lon: float,
) -> None:
    """Publishes a loss_report_created event to the Redis Stream."""
    redis: aioredis.Redis = aioredis.from_url(redis_url, decode_responses=False)
    try:
        await _publish(redis, loss_report_id, object_name, lat, lon)
    finally:
        await redis.aclose()
