"""
Proactive Draft Claim Creation — Phase 6 Task 3.

For every unprocessed WeatherEvent (created by weather_monitor_service.py),
finds every farm within its affected_radius_km (Task 2 — geo_queries.py) and
auto-generates a `pending_farmer_confirmation` LossReport for each matched
farm, pre-filled with location, a mapped incident_type, and the event date.

Design note on WeatherEvent linkage: weather_events.loss_report_id is a
single FK (one event -> at most one report). A single detected event can
match many farms, so instead of trying to point one WeatherEvent row at many
LossReports, each generated draft gets its own claim-linked WeatherEvent row
(a copy of the detection's rainfall/temp/wind/anomaly data, scoped to that
farm's location). This mirrors how weather_service.py already attaches
weather data to a single filed claim, and avoids any schema/migration change.

These drafts are intentionally excluded from the Official Verification
Dashboard (see the status filter added in app/api/reports.py) until a farmer
confirms them with GPS + photo evidence (Task 4), which flips status to
"submitted" through the existing submission flow.
"""
from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.geo_queries import match_farms_to_weather_event
from app.models.crop import Crop
from app.models.farm import Farm
from app.models.loss_report import LossReport
from app.models.weather_event import WeatherEvent

logger = logging.getLogger(__name__)

# Maps the event_type labels produced by weather_monitor_service._classify_severity()
# to the canonical incident_type values from app/api/reports.py::VALID_INCIDENT_TYPES.
EVENT_TYPE_TO_INCIDENT_TYPE: dict[str, str] = {
    "Heavy Rainfall / Flood Risk": "Flood",
    "Severe Windstorm / Cyclone Risk": "Cyclone",
    "Extreme Heat / Drought Risk": "Drought",
    "Frost / Cold Snap Risk": "Frost",
}

DRAFT_STATUS = "pending_farmer_confirmation"

# The monitor polls hourly, so one storm is detected many times. A farm that already
# has a claim or draft for the same kind of loss in this window gets no new draft.
DRAFT_COOLDOWN = timedelta(days=3)


def _map_incident_type(event_type: str | None) -> str:
    if event_type and event_type in EVENT_TYPE_TO_INCIDENT_TYPE:
        return EVENT_TYPE_TO_INCIDENT_TYPE[event_type]
    logger.warning(
        "Unmapped WeatherEvent.event_type '%s' — defaulting draft incident_type to 'Flood'.",
        event_type,
    )
    return "Flood"


async def _pick_active_crop(db: AsyncSession, farm_id) -> Crop | None:
    """
    'Currently active' crop for a farm = the one with the most recent
    sowing_date. Crop has no is_active flag, and Farm.crops is a list, so we
    query directly rather than relying on lazy relationship access (unsafe
    under asyncio without an explicit loader). Crops with no sowing_date sort
    last, so they're only picked if nothing else has a date.
    """
    stmt = (
        select(Crop)
        .where(Crop.farm_id == farm_id)
        .order_by(Crop.sowing_date.desc().nullslast())
    )
    result = await db.execute(stmt)
    return result.scalars().first()


async def generate_draft_claims_for_event(db: AsyncSession, event: WeatherEvent) -> int:
    """
    Task 2 + 3 — matches farms to `event`, creates a draft LossReport per
    matched farm (skipping any farm with no crops registered), and marks the
    source event processed=True so it isn't picked up again next poll cycle.

    Returns the number of draft LossReports created.
    """
    farms: list[Farm] = await match_farms_to_weather_event(db, event)

    if not farms:
        event.processed = True
        await db.commit()
        return 0

    incident_type = _map_incident_type(event.event_type)
    created = 0

    covered = set((await db.execute(
        select(LossReport.farm_id).where(
            LossReport.farm_id.in_([farm.id for farm in farms]),
            LossReport.incident_type == incident_type,
            LossReport.incident_time >= event.timestamp - DRAFT_COOLDOWN,
        )
    )).scalars())

    for farm in farms:
        if farm.id in covered:
            continue
        crop = await _pick_active_crop(db, farm.id)
        if crop is None:
            logger.info(
                "Skipping farm %s for weather event %s — no crops registered.",
                farm.id, event.id,
            )
            continue

        draft = LossReport(
            farmer_id=farm.farmer_id,
            farm_id=farm.id,
            crop_id=crop.id,
            incident_type=incident_type,
            incident_time=event.timestamp,
            description=(
                f"Auto-generated from detected {event.event_type or incident_type} "
                f"({event.source}). Please confirm with GPS location and a photo "
                "of the affected crop."
            ),
            location=farm.location,
            status=DRAFT_STATUS,
            priority="medium",
            confidence_score=0.00,
        )
        db.add(draft)
        await db.flush()  # need draft.id for the linked WeatherEvent below

        linked_event = WeatherEvent(
            loss_report_id=draft.id,
            location=farm.location,
            affected_radius_km=event.affected_radius_km,
            rainfall_mm=event.rainfall_mm,
            max_temperature=event.max_temperature,
            wind_speed_kmh=event.wind_speed_kmh,
            event_type=event.event_type,
            anomaly_score=event.anomaly_score,
            source=event.source,
            timestamp=event.timestamp,
            processed=True,
        )
        db.add(linked_event)
        created += 1

        logger.info(
            "Draft claim %s created for farm %s (crop %s) from weather event %s.",
            draft.id, farm.id, crop.id, event.id,
        )

    event.processed = True
    await db.commit()
    return created


async def process_pending_weather_events(db: AsyncSession) -> int:
    """
    Entry point called from the weather monitor worker each poll cycle.
    Finds every unprocessed WeatherEvent (regional detections written by
    weather_monitor_service.poll_weather_for_all_regions) and turns each into
    draft claims. Returns the total number of draft LossReports created
    across all events processed this cycle.
    """
    event_ids = (await db.execute(
        select(WeatherEvent.id).where(WeatherEvent.processed.is_(False))
    )).scalars().all()

    total_created = 0
    for event_id in event_ids:
        try:
            # Loaded one by one, because a rollback below expires every loaded event.
            event = await db.get(WeatherEvent, event_id, populate_existing=True)
            total_created += await generate_draft_claims_for_event(db, event)
        except Exception:
            logger.exception(
                "Failed generating draft claims for weather event %s — leaving "
                "unprocessed for retry next cycle.", event_id,
            )
            await db.rollback()

    return total_created
