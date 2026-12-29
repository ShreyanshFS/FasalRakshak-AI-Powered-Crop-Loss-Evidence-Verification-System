"""Confirm a real Open-Meteo Ludhiana event on an empty local test database."""
import json
from datetime import datetime
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import select

from app.db.session import AsyncSessionLocal
from app.models.weather_event import WeatherEvent
from app.models.loss_report import LossReport
from app.services.draft_claim_service import process_pending_weather_events
from app.services.weather_monitor_service import _classify_severity
from app.services.storage_service import _get_client
import asyncio
import sys
import uuid
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.config import settings
from tests.integration.test_e2e_report_workflow import (
    TEST_LAT, TEST_LNG, TEST_INCIDENT_TIME, _auth, _register, _wait_for_ai_processing,
)


async def check(path: Path):
    if settings.app_env != "test" or settings.notification_dispatch_enabled:
        raise RuntimeError("Requires the local test environment with SMS disabled")
    assert "/weathercheck_" in str(settings.database_url) and settings.minio_endpoint == "127.0.0.1:19000"
    daily = json.loads(path.read_text())["daily"]
    rain = max(daily["rain_sum"])
    i = daily["rain_sum"].index(rain)
    heat, wind = daily["temperature_2m_max"][i], daily["wind_speed_10m_max"][i]
    signal = _classify_severity(rain, wind, heat)
    assert signal and signal.event_type.startswith("Heavy Rainfall")
    incident = datetime.fromisoformat(daily["time"][i] + "T12:00:00+05:30")
    photo = _get_client().get_object(settings.minio_bucket_name, "evidence/demo-0.jpg").read()
    async with app.router.lifespan_context(app), AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        async def token(role):
            return await _register(client, role=role, phone=uuid.uuid4().hex[:16],
                                   password=uuid.uuid4().hex, name="Weather integration test")

        farmer, official = await token("farmer"), await token("official")
        stranger = await token("farmer")
        data = dict(crop_type="Wheat", incident_type="Flood", district="Ludhiana",
                    state="Punjab", village="Integration", lat=str(TEST_LAT), lng=str(TEST_LNG),
                    incident_time=TEST_INCIDENT_TIME, submission_id=uuid.uuid4().hex)

        async def submit(who):
            return await client.post("/api/reports/submit", headers=_auth(who), data=data,
                                     files={"file": ("evidence.jpg", photo, "image/jpeg")})

        async def reviewer(path=""):
            response = await client.get("/api/reports" + path, headers=_auth(official))
            assert response.status_code == 200
            return response.json()["data"]

        first = await submit(farmer)
        assert first.status_code == 201
        await _wait_for_ai_processing(client, official, first.json()["data"]["id"])
        async with AsyncSessionLocal() as db:
            db.add(WeatherEvent(location=from_shape(Point(TEST_LNG, TEST_LAT), srid=4326),
                                rainfall_mm=rain, max_temperature=heat, wind_speed_kmh=wind,
                                event_type=signal.event_type, source="Open-Meteo Archive",
                                timestamp=incident, affected_radius_km=10, processed=False))
            await db.commit()
            assert await process_pending_weather_events(db) == 1
            assert await process_pending_weather_events(db) == 0
            draft = await db.scalar(select(LossReport).where(
                LossReport.status == "pending_farmer_confirmation"))
            draft_id = str(draft.id)
        assert len(await reviewer()) == 1
        assert (await reviewer("/geo-summary"))[0]["report_count"] == 1
        data.update(draft_id=draft_id, submission_id=uuid.uuid4().hex, incident_time=incident.isoformat())
        assert (await submit(stranger)).status_code == 404
        for _ in range(2):
            result = await submit(farmer)
            assert result.status_code == 201 and result.json()["data"]["id"] == draft_id
        data.update(submission_id=uuid.uuid4().hex)
        assert (await submit(farmer)).status_code == 409
        await _wait_for_ai_processing(client, official, draft_id)
        assert len(await reviewer()) == 2
        assert (await reviewer("/geo-summary"))[0]["report_count"] == 2
        print("Passed weather draft creation, privacy, confirmation, retries and GIS counts")


if __name__ == "__main__":
    asyncio.run(check(Path(sys.argv[1])))
