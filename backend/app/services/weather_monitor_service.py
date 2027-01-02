"""
Proactive Weather Monitoring — Phase 6 Task 1.

Polls the Open-Meteo *forecast* API (current conditions + next-day forecast)
for every region where farms are registered, and persists a WeatherEvent row
whenever a metric crosses a severe-weather threshold.

This module only detects and records events — it does NOT create draft claims
or match farms (that's Task 2, in app/db/geo_queries.py, and Task 3, which
comes later). Events are written with loss_report_id=None and processed=False
so a later worker can pick them up.

NOTE: this is separate from app/services/weather_service.py, which queries the
Open-Meteo *historical archive* API to correlate weather against a single
already-filed claim's exact date/location. This service polls forward-looking
conditions across all farm regions instead.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from geoalchemy2.elements import WKTElement
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.geo_queries import FarmRegion, get_distinct_farm_regions
from app.models.weather_event import WeatherEvent

logger = logging.getLogger(__name__)


@dataclass
class SevereWeatherSignal:
    event_type: str
    rainfall_mm: float
    max_temperature: float
    wind_speed_kmh: float


def classify_forecast(current: dict, daily: dict) -> SevereWeatherSignal | None:
    """
    Returns a signal only if at least one metric crosses its severe threshold
    (app/config.py). Uses the worst of the current reading and today's forecast,
    so a dry hour does not hide a flood and a mild afternoon does not hide frost.
    Event-type labels are mapped to incident types in draft_claim_service.py.
    """
    def readings(current_key: str, daily_key: str) -> list[float]:
        values = [current.get(current_key), *(daily.get(daily_key) or [])[:1]]
        return [float(v) for v in values if v is not None]

    rainfall = max(readings("rain", "rain_sum"), default=0.0)
    wind = max(readings("wind_speed_10m", "wind_speed_10m_max"), default=0.0)
    hottest = max(readings("temperature_2m", "temperature_2m_max"), default=25.0)
    coldest = min(readings("temperature_2m", "temperature_2m_min"), default=25.0)

    if rainfall >= settings.weather_severe_rainfall_mm:
        return SevereWeatherSignal("Heavy Rainfall / Flood Risk", rainfall, hottest, wind)
    if wind >= settings.weather_severe_wind_kmh:
        return SevereWeatherSignal("Severe Windstorm / Cyclone Risk", rainfall, hottest, wind)
    if hottest >= settings.weather_severe_heat_c:
        return SevereWeatherSignal("Extreme Heat / Drought Risk", rainfall, hottest, wind)
    if coldest <= settings.weather_severe_frost_c:
        return SevereWeatherSignal("Frost / Cold Snap Risk", rainfall, hottest, wind)
    return None


async def _fetch_forecast(client: httpx.AsyncClient, lat: float, lon: float) -> dict:
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "rain,temperature_2m,wind_speed_10m",
        "daily": "rain_sum,temperature_2m_max,temperature_2m_min,wind_speed_10m_max",
        "forecast_days": 2,
        "timezone": "auto",
    }
    resp = await client.get(settings.open_meteo_forecast_url, params=params)
    resp.raise_for_status()
    return resp.json()


async def _existing_unprocessed_nearby(db: AsyncSession, lat: float, lon: float) -> bool:
    """
    Dedup guard — skip creating a new WeatherEvent if an unprocessed one
    already exists near this region (avoids spawning a fresh event every poll
    cycle for the same ongoing storm).

    UNIT ASSUMPTION (please verify against the model):
    ST_DWithin's third argument is interpreted differently depending on the
    SRID-4326 column type:
      - Geometry column  -> distance is in DEGREES. settings.weather_grid_size_degrees
        is used as-is. This is what the code below assumes, matching the
        setting's name.
      - Geography column -> distance is in METERS. If WeatherEvent.location
        turns out to be Geography, swap the constant below to
        settings.weather_grid_size_km * 1000 (add that setting) instead of
        reusing the degrees value — do NOT just multiply degrees by ~111km,
        since that conversion is latitude-dependent and only approximate.

    TODO: confirm WeatherEvent.location's column type in
    app/models/weather_event.py and delete whichever branch doesn't apply.
    """
    point = WKTElement(f"POINT({lon} {lat})", srid=4326)

    # --- Geometry-column path (current assumption, degrees) ---
    dedup_radius = settings.weather_grid_size_degrees
    # --- If WeatherEvent.location is Geography instead, replace the line
    #     above with:
    #   dedup_radius = settings.weather_grid_size_km * 1000
    #     and add `weather_grid_size_km: float` to app/config.py.

    stmt = select(WeatherEvent.id).where(
        WeatherEvent.processed.is_(False),
        func.ST_DWithin(WeatherEvent.location, point, dedup_radius),
    )
    result = await db.execute(stmt)
    return result.first() is not None


async def poll_weather_for_all_regions(db: AsyncSession) -> int:
    """
    Core routine for the background job: fetch every distinct farm region,
    check Open-Meteo, and persist a WeatherEvent for any region crossing a
    severe threshold. Returns the number of new WeatherEvent rows created.
    """
    regions: list[FarmRegion] = await get_distinct_farm_regions(db)
    if not regions:
        logger.info("No registered farms yet — skipping weather poll.")
        return 0

    created = 0
    async with httpx.AsyncClient(timeout=10.0) as client:
        for region in regions:
            try:
                data = await _fetch_forecast(client, region.lat, region.lon)
            except httpx.HTTPError as exc:
                logger.warning(
                    "Open-Meteo fetch failed for region (%.4f, %.4f): %s",
                    region.lat, region.lon, exc,
                )
                continue

            signal = classify_forecast(data.get("current", {}), data.get("daily", {}))
            if signal is None:
                continue

            if await _existing_unprocessed_nearby(db, region.lat, region.lon):
                logger.info(
                    "Severe weather at (%.4f, %.4f) already has an open unprocessed "
                    "event — skipping duplicate.", region.lat, region.lon,
                )
                continue

            event = WeatherEvent(
                location=WKTElement(f"POINT({region.lon} {region.lat})", srid=4326),
                affected_radius_km=settings.weather_event_radius_km,
                rainfall_mm=signal.rainfall_mm,
                max_temperature=signal.max_temperature,
                wind_speed_kmh=signal.wind_speed_kmh,
                event_type=signal.event_type,
                source="Open-Meteo Forecast API",
                timestamp=datetime.now(UTC),
                processed=False,
            )
            db.add(event)
            created += 1
            logger.warning(
                "Severe weather detected: %s near (%.4f, %.4f) — covering %d farm(s).",
                signal.event_type, region.lat, region.lon, region.farm_count,
            )

    if created:
        await db.commit()
    return created
