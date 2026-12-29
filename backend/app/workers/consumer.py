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
from sqlalchemy import select

import redis.asyncio as aioredis

from app.config import settings
from app.db.session import AsyncSessionLocal
from app.models.loss_report import LossReport
from app.workers.ai_pipeline import run_ai_pipeline

logger = logging.getLogger(__name__)

BLOCK_MS = 5_000   # Block on XREADGROUP for up to 5 seconds before looping
MAX_RETRIES = 3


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
    object_name = fields[b"object_name"].decode()
    lat = float(fields[b"lat"].decode())
    lon = float(fields[b"lon"].decode())

    # Phase 9 -- optional drone/multispectral object key. Absent for any
    # claim submitted without a drone capture, and absent entirely from
    # older stream entries recorded before this field existed.
    raw_drone_object_name = fields.get(b"drone_object_name")
    drone_object_name = raw_drone_object_name.decode() if raw_drone_object_name is not None else None

    async with AsyncSessionLocal() as db:
        report = await db.get(LossReport, loss_report_id, with_for_update=True)
        if report is not None and (report.pending_evidence or report.status == "submitted"):
            report.pending_evidence = None
            report.next_dispatch = None
            await run_ai_pipeline(
                db, report, object_name, lat, lon, drone_object_name=drone_object_name,
            )

    await redis.xack(settings.redis_stream_name, settings.redis_consumer_group, msg_id)
    logger.info("Processed and ACKed event %s for report %s", msg_id, loss_report_id)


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
) -> None:
    """Publishes a loss_report_created event to the Redis Stream."""
    redis: aioredis.Redis = aioredis.from_url(redis_url, decode_responses=False)
    fields = {
        "loss_report_id": loss_report_id,
        "object_name": object_name,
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
