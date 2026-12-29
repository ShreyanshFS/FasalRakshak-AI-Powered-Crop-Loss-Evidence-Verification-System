"""Check 5 km matching against a known farm without inserting weather records."""
import asyncio

from app.config import settings
from app.db.session import AsyncSessionLocal
# Import init_db first (not called) purely so every model module gets
# imported and registered with SQLAlchemy's mapper registry before we
# instantiate WeatherEvent below. WeatherEvent has a relationship("LossReport")
# and SQLAlchemy can't resolve that string reference unless the LossReport
# class has actually been imported somewhere first.
import app.db.init_db  # noqa: F401
from app.models.weather_event import WeatherEvent
from app.db.geo_queries import match_farms_to_weather_event

from app.models.farm import Farm
from sqlalchemy import select
from geoalchemy2.shape import from_shape, to_shape
from shapely.geometry import Point


async def main():
    async with AsyncSessionLocal() as session:
        if settings.app_env != "test":
            raise RuntimeError("Run against the local test database only")
        farm = await session.scalar(select(Farm).where(Farm.location.is_not(None)).limit(1))
        if farm is None:
            raise RuntimeError("Submit a test claim to establish a farm first")
        point = to_shape(farm.location)
        # Only latitude changes. One degree spans about 111 km.
        for offset, expected in ((0.0143, True), (0.09, False)):
            event = WeatherEvent(location=from_shape(Point(point.x, point.y + offset), srid=4326),
                                 affected_radius_km=5.0)
            matches = await match_farms_to_weather_event(session, event)
            assert any(match.id == farm.id for match in matches) == expected
        print("5 km match included the nearby farm and excluded it at 10 km")


if __name__ == "__main__":
    asyncio.run(main())
