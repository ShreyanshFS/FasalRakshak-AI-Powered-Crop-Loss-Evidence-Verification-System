"""
PostGIS spatial queries — Phase 6 Tasks 1 & 2.

get_distinct_farm_regions(): clusters all registered farms into coarse grid
    cells so the weather monitor polls Open-Meteo once per region instead of
    once per farm (avoids hammering the API as farm count grows).

match_farms_to_weather_event(): given a detected WeatherEvent, returns every
    Farm within its affected_radius_km — the PostGIS "farm matching" step.
    Uses a geography cast so distance is true great-circle metres, not raw
    degree deltas (1° longitude != 1° latitude except at the equator).
"""
from __future__ import annotations

from dataclasses import dataclass

from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.farm import Farm
from app.models.weather_event import WeatherEvent


@dataclass
class FarmRegion:
    """A representative polling point covering a cluster of nearby farms."""
    lat: float
    lon: float
    farm_count: int


async def get_distinct_farm_regions(db: AsyncSession) -> list[FarmRegion]:
    """
    Task 1 support — groups farms into grid cells (ST_SnapToGrid) sized by
    settings.weather_grid_size_degrees (default 0.5° ≈ 55km) and returns the
    centroid of each cell as the point to poll Open-Meteo for.
    """
    grid_size = settings.weather_grid_size_degrees
    snap_expr = func.ST_SnapToGrid(Farm.location, grid_size)

    stmt = (
        select(
            func.ST_Y(func.ST_Centroid(func.ST_Collect(Farm.location))).label("lat"),
            func.ST_X(func.ST_Centroid(func.ST_Collect(Farm.location))).label("lon"),
            func.count(Farm.id).label("farm_count"),
        )
        .group_by(snap_expr)
    )
    result = await db.execute(stmt)
    return [
        FarmRegion(lat=float(row.lat), lon=float(row.lon), farm_count=row.farm_count)
        for row in result.all()
    ]


async def match_farms_to_weather_event(db: AsyncSession, event: WeatherEvent) -> list[Farm]:
    """
    Task 2 — returns every farm whose registered location falls within
    event.affected_radius_km of the event's detected location.

    Compares the two stored columns inside the database. Sending a location that was
    loaded from the database back as a query parameter fails with "invalid geometry".
    """
    radius_metres = float(event.affected_radius_km) * 1000.0

    stmt = select(Farm).join(WeatherEvent, WeatherEvent.id == event.id).where(
        func.ST_DWithin(
            cast(Farm.location, Geography),
            cast(WeatherEvent.location, Geography),
            radius_metres,
        )
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())
