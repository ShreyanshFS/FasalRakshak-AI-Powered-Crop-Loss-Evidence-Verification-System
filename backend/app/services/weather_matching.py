"""
Phase 6 - Sub-phase B: PostGIS Farm Matching

Given a WeatherEvent (with a location Point and affected_radius_km),
find all Farm records whose location falls within that radius.

Uses PostGIS ST_DWithin with an explicit ::geography cast so distance
is measured in real-world meters (great-circle distance), not raw
degrees of latitude/longitude.
"""

import uuid

from geoalchemy2.functions import ST_DWithin
from sqlalchemy import cast, select
from sqlalchemy.ext.asyncio import AsyncSession
from geoalchemy2 import Geography

from app.models.farm import Farm
from app.models.weather_event import WeatherEvent


async def find_farms_in_radius(
    db: AsyncSession,
    weather_event: WeatherEvent,
) -> list[Farm]:
    """
    Return all Farm rows within `weather_event.affected_radius_km` of the
    event's detected location. Distance is computed in meters via a
    geography cast on both sides of the comparison.
    """
    radius_meters = float(weather_event.affected_radius_km) * 1000

    stmt = select(Farm).where(
        ST_DWithin(
            cast(Farm.location, Geography),
            cast(weather_event.location, Geography),
            radius_meters,
        )
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def find_farm_ids_in_radius(
    db: AsyncSession,
    event_location,
    radius_km: float,
) -> list[uuid.UUID]:
    """
    Lower-level variant: pass a raw PostGIS location + radius directly,
    without needing a persisted WeatherEvent row first. Useful when
    checking a candidate event (e.g. straight from the Open-Meteo poll)
    before deciding whether it's worth saving.
    """
    radius_meters = radius_km * 1000

    stmt = select(Farm.id).where(
        ST_DWithin(
            cast(Farm.location, Geography),
            cast(event_location, Geography),
            radius_meters,
        )
    )
    result = await db.execute(stmt)
    return [row[0] for row in result.all()]
