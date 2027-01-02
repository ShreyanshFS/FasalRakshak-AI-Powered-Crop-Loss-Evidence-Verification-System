"""A claim must always reach an official, whatever fails on the way."""
import asyncio
import secrets
import time
import uuid
from datetime import UTC, datetime

import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import func, select

from app.api import reports
from app.db.session import AsyncSessionLocal
from app.models.farm import Farm
from app.models.loss_report import LossReport
from app.models.user import User
from app.models.weather_event import WeatherEvent
from app.services import weather_service
from app.services.auth_service import create_access_token, create_user
from app.services.draft_claim_service import process_pending_weather_events
from app.workers import consumer
from tests.helpers.photos import make_photo

pytestmark = pytest.mark.integration


async def _login(role: str) -> dict[str, str]:
    async with AsyncSessionLocal() as db:
        user = await create_user(db, f"Test {role}", secrets.token_hex(8),
                                 secrets.token_hex(16), role, "en")
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role, user.name)}"}


async def _submit(client, headers, photo=None, **extra):
    return await client.post("/api/reports/submit", headers=headers, data={
        "crop_type": "Wheat", "incident_type": "Flood", "village": "Testpur",
        "district": "Ludhiana", "state": "Punjab", "lat": "30.9010", "lng": "75.8573",
        "incident_time": "2025-07-15T10:30:00+00:00", **extra,
    }, files={"file": ("photo.jpg", photo or make_photo(), "image/jpeg")})


async def _until_reviewable(client, official, report_id, timeout=25):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        listing = (await client.get("/api/reports", headers=official)).json()["data"]
        report = next(r for r in listing if r["id"] == report_id)
        if report["status"] != "submitted":
            return report
        await asyncio.sleep(0.5)
    pytest.fail(f"Claim still stuck in 'submitted' after {timeout}s")


@pytest.fixture(autouse=True)
def canned_weather(monkeypatch):
    async def fetch(**_):
        return weather_service.WeatherResult(
            rainfall_mm=40, max_temperature=30, min_temperature=22, wind_speed_kmh=10,
            event_type="Heavy Rainfall", anomaly_score=80, source="test",
            timestamp=datetime(2025, 7, 15))
    monkeypatch.setattr(weather_service, "fetch_weather_correlation", fetch)


async def test_one_processing_failure_is_retried(client, monkeypatch):
    real, calls = consumer.run_ai_pipeline, []

    async def flaky(*args):
        calls.append(1)
        if len(calls) == 1:
            raise TimeoutError("weather API timed out")
        await real(*args)

    monkeypatch.setattr(consumer, "run_ai_pipeline", flaky)
    farmer, official = await _login("farmer"), await _login("official")
    report_id = (await _submit(client, farmer)).json()["data"]["id"]
    report = await _until_reviewable(client, official, report_id)
    assert report["status"] == "under_review"
    assert report["confidence_score"] > 0
    assert len(calls) == 2


async def test_permanent_failure_goes_to_manual_review(client, monkeypatch):
    async def broken(*_):
        raise RuntimeError("always fails")

    monkeypatch.setattr(consumer, "run_ai_pipeline", broken)
    farmer, official = await _login("farmer"), await _login("official")
    report_id = (await _submit(client, farmer)).json()["data"]["id"]
    report = await _until_reviewable(client, official, report_id)
    assert report["status"] == "under_review"
    assert report["evidence_image_url"], "the official still needs the photo"
    assert [f["flag_type"] for f in report["anomaly_flags"]] == ["processing_failed"]

    decision = await client.patch(f"/api/reports/{report_id}/status", headers=official,
                                  data={"status": "verified", "remarks": "Checked by hand"})
    assert decision.status_code == 200


async def test_claim_survives_a_lost_queue_event(client, monkeypatch):
    async def redis_down(**_):
        raise ConnectionError("redis down")

    monkeypatch.setattr(reports, "publish_ai_event", redis_down)
    farmer, official = await _login("farmer"), await _login("official")
    response = await _submit(client, farmer)
    assert response.status_code == 201, "the claim is saved, so the farmer must be told so"
    report = await _until_reviewable(client, official, response.json()["data"]["id"])
    assert report["confidence_score"] > 0


async def test_resending_the_same_claim_does_not_duplicate_it(client):
    farmer, official = await _login("farmer"), await _login("official")
    photo, report_id = make_photo(), str(uuid.uuid4())
    first = await _submit(client, farmer, photo, report_id=report_id)
    again = await _submit(client, farmer, photo, report_id=report_id)
    assert first.json()["data"]["id"] == again.json()["data"]["id"] == report_id
    mine = (await client.get("/api/reports/me", headers=farmer)).json()["data"]
    assert len(mine) == 1
    report = await _until_reviewable(client, official, report_id)
    assert "image_duplicate" not in [f["flag_type"] for f in report["anomaly_flags"]]

    stranger = await _submit(client, await _login("farmer"), report_id=report_id)
    assert stranger.status_code == 409


async def test_reused_photo_is_still_flagged(client):
    official, photo = await _login("official"), make_photo()
    for expected in ([], ["image_duplicate"]):
        farmer = await _login("farmer")
        report_id = (await _submit(client, farmer, photo)).json()["data"]["id"]
        report = await _until_reviewable(client, official, report_id)
        assert [f["flag_type"] for f in report["anomaly_flags"]] == expected


async def test_ongoing_storm_creates_one_draft_per_farm(client, db_session):
    farmer = await _login("farmer")
    # A remote point, so farms from other tests are not matched.
    lat, lng = 11.0 + secrets.randbelow(1000) / 1000, 92.0 + secrets.randbelow(1000) / 1000
    await _submit(client, farmer, lat=str(lat), lng=str(lng), incident_type="Hail")
    farm = (await db_session.execute(
        select(Farm).join(User, Farm.farmer_id == User.id).order_by(User.created_at.desc()).limit(1)
    )).scalar_one()
    for _ in range(3):
        # Separate sessions, as in production: the monitor saves events, then reloads them.
        async with AsyncSessionLocal() as db:
            db.add(WeatherEvent(location=from_shape(Point(lng, lat), srid=4326),
                                affected_radius_km=1, rainfall_mm=90, source="test",
                                event_type="Heavy Rainfall / Flood Risk",
                                timestamp=datetime.now(UTC)))
            await db.commit()
        async with AsyncSessionLocal() as db:
            await process_pending_weather_events(db)
    drafts = await db_session.scalar(select(func.count()).select_from(LossReport).where(
        LossReport.farm_id == farm.id, LossReport.status == "pending_farmer_confirmation"))
    assert drafts == 1
