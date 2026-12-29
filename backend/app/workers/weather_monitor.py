"""
Weather Monitoring Background Worker — Phase 6 Tasks 1 & 3.
Long-running asyncio loop launched from the FastAPI lifespan (same pattern as
app/workers/consumer.py). Each cycle:
  1. Polls Open-Meteo every settings.weather_poll_interval_seconds and
     persists WeatherEvent rows for any region crossing a severe-weather
     threshold (Task 1 — weather_monitor_service.py).
  2. Matches farms to any unprocessed WeatherEvent and auto-generates
     pending_farmer_confirmation draft claims (Task 3 — draft_claim_service.py),
     in the same DB session so a crash between the two steps can't leave
     events detected-but-never-matched for longer than one retry cycle.
"""
from __future__ import annotations

import asyncio
import logging

from app.config import settings
from app.db.session import AsyncSessionLocal
from app.services.draft_claim_service import process_pending_weather_events
from app.services.weather_monitor_service import poll_weather_for_all_regions

logger = logging.getLogger(__name__)


async def run_weather_monitor() -> None:
    """Long-running weather polling loop. Launched as a background task."""
    logger.info(
        "Weather monitor started — polling every %ds.",
        settings.weather_poll_interval_seconds,
    )
    while True:
        try:
            async with AsyncSessionLocal() as db:
                created_events = await poll_weather_for_all_regions(db)
                if created_events:
                    logger.warning(
                        "Weather monitor created %d new WeatherEvent(s).", created_events
                    )

                created_drafts = await process_pending_weather_events(db)
                if created_drafts:
                    logger.warning(
                        "Weather monitor generated %d new draft claim(s) pending "
                        "farmer confirmation.", created_drafts,
                    )
        except asyncio.CancelledError:
            logger.info("Weather monitor shutting down.")
            break
        except Exception:
            logger.exception("Weather monitor poll cycle failed — retrying next interval.")

        try:
            await asyncio.sleep(settings.weather_poll_interval_seconds)
        except asyncio.CancelledError:
            logger.info("Weather monitor shutting down.")
            break
