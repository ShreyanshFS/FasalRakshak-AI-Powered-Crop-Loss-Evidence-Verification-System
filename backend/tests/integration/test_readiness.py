"""Regression tests for the disposable PostGIS and Redis stack."""
import asyncio
import csv
import io
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import select

from app.models.case_history import CaseHistory
from app.models.crop import Crop
from app.models.evidence import Evidence
from app.models.farm import Farm
from app.models.loss_report import LossReport
from app.models.user import User
from app.services.auth_service import create_access_token
from app.workers import consumer

pytestmark = pytest.mark.integration


async def setup_reports(db, status, timestamps):
    point = from_shape(Point(77, 28), srid=4326)
    district = uuid.uuid4().hex
    farmer = User(name="रीना शर्मा", phone=uuid.uuid4().hex[:16], role="farmer",
                  hashed_password="unused", language="hi")
    admin = User(name="Admin", phone=uuid.uuid4().hex[:16], role="admin",
                 hashed_password="unused", language="en")
    db.add_all([farmer, admin])
    await db.flush()
    farm = Farm(farmer_id=farmer.id, farm_name="Field", village="कृषि क्षेत्र",
                district=district, state="उत्तर प्रदेश", location=point)
    db.add(farm)
    await db.flush()
    crop = Crop(farm_id=farm.id, crop_type="गेहूँ")
    db.add(crop)
    await db.flush()
    items = [LossReport(farmer_id=farmer.id, farm_id=farm.id, crop_id=crop.id,
                        location=point, status=status, incident_time=t, incident_type="Flood",
                        evidence_checks={"photo_quality": 90}) for t in timestamps]
    db.add_all(items)
    await db.commit()
    token = create_access_token(admin.id, admin.role, admin.name)
    return {"Authorization": "Bearer " + token}, farm, items


async def test_ist_day_and_batch_history(client, db_session):
    start = datetime(2026, 3, 31, 18, 30, tzinfo=UTC)
    tick = timedelta(microseconds=1)
    end = start + timedelta(days=1)
    headers, farm, items = await setup_reports(
        db_session, "verified", [start - tick, start, end - tick, end]
    )
    expected = {str(items[1].id), str(items[2].id)}
    day = "2026-04-01"
    response = await client.get("/api/reports/export", headers=headers, params={
        "format": "csv", "from_date": day, "to_date": day,
    })
    assert response.status_code == 200
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert {r["Report ID"] for r in rows if r["District"] == farm.district} == expected
    assert all(r["Incident Date"] == day for r in rows)
    bad = await client.get("/api/reports/export?from_date=2026-04-02&to_date=2026-04-01",
                           headers=headers)
    assert bad.status_code == 422
    db_session.add(CaseHistory(loss_report_id=items[1].id, old_status="under_review",
                               new_status="verified", remarks="PMFBY batch export awaiting review"))
    await db_session.commit()
    payload = {"state": farm.state, "district": farm.district,
               "date_range": {"start": day, "end": day}}
    path = "/api/reports/batch-export"
    batch = await client.post(path, headers=headers, json=payload)
    assert batch.status_code == 200, batch.text
    claims = batch.json()["data"]["claims"]
    assert {r["claim_id"] for r in claims} == expected
    assert all(r["incident_time"].startswith(day) for r in claims)
    repeat = await client.post(path, headers=headers, json=payload)
    assert repeat.json()["data"]["claim_count"] == 0


async def test_decisions_and_hindi_certificate(client, db_session):
    headers, _, items = await setup_reports(db_session, "under_review", [datetime.now(UTC)])
    path = f"/api/reports/{items[0].id}"

    async def change(status, expected):
        response = await client.patch(path + "/status", headers=headers,
                                      data={"status": status, "remarks": "Review"})
        assert response.status_code == expected, response.text

    await change("under_review", 409)
    await change("more_info_required", 200)
    await change("verified", 409)
    await change("under_review", 200)
    await change("verified", 200)
    await change("rejected", 409)
    await change("under_review", 409)
    pdf = await client.get(path + "/certificate", headers=headers)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF") and pdf.content.count(b"/Subtype /Image") >= 4


async def test_one_refresh_winner_and_rollback(client, monkeypatch):
    registration = await client.post("/api/auth/register", json={
        "phone": uuid.uuid4().hex[:16], "name": "Concurrent", "password": uuid.uuid4().hex,
    })
    body = {"refresh_token": registration.json()["data"]["refresh_token"]}
    path = "/api/auth/refresh"
    from app.api import auth
    with monkeypatch.context() as patch:
        patch.setattr(auth, "create_refresh_token", AsyncMock(side_effect=RuntimeError("test")))
        with pytest.raises(RuntimeError, match="test"):
            await client.post(path, json=body)
    responses = await asyncio.gather(*(client.post(path, json=body) for _ in range(2)))
    assert sorted(r.status_code for r in responses) == [200, 401]
    replacement = next(r.json()["data"]["refresh_token"] for r in responses if r.status_code == 200)
    assert (await client.post(path, json={"refresh_token": replacement})).status_code == 200


async def test_bounded_processing_and_replay(db_session, monkeypatch):
    _, _, items = await setup_reports(db_session, "submitted", [datetime.now(UTC)])
    report = items[0]
    report.pending_evidence = {"object_name": "evidence/fixture-1.jpg", "lat": 28, "lon": 77}
    await db_session.commit()
    calls = AsyncMock(side_effect=RuntimeError("forced job failure"))
    monkeypatch.setattr(consumer, "run_ai_pipeline", calls)
    redis = AsyncMock()
    for attempt in (1, 1, 2, 3, 3):
        fields = {b"loss_report_id": str(report.id).encode(), b"attempt": str(attempt).encode()}
        await consumer._process_message(redis, b"1-1", fields)
        await db_session.refresh(report)
        if attempt < 3:
            assert report.pending_evidence["attempt"] == attempt + 1
            assert report.next_dispatch is not None
    assert calls.await_count == 3 and redis.xack.await_count == 5
    assert report.status == "under_review" and report.priority == "high"
    assert report.evidence_checks["manual_check_needed"]
    assert report.next_dispatch is None and report.pending_evidence is None
    evidence = await db_session.scalars(select(Evidence).filter_by(loss_report_id=report.id))
    assert evidence.one().file_url == "evidence/fixture-1.jpg"
