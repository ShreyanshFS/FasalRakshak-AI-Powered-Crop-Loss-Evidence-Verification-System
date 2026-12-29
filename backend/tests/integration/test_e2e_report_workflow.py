"""
End-to-end integration test — Phase 4 / TESTING.md §2.

Flow: farmer submits report (reused MinIO image) → AI pipeline scores it →
official reviews inbox → official verifies/rejects → audit log written.

Requires: docker compose up -d (Postgres, Redis, MinIO) and network for Open-Meteo.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.config import settings
from app.models.case_history import CaseHistory
from tests.helpers.demo_images import load_demo_images

pytestmark = pytest.mark.integration

# Ludhiana, Punjab — coords used in prior manual testing (CHANGELOG verified run)
TEST_LAT = 30.9010
TEST_LNG = 75.8573
# Monsoon 2025 date with known rainfall in the region (Open-Meteo archive)
TEST_INCIDENT_TIME = "2025-07-15T10:30:00+00:00"


async def _register(client: AsyncClient, *, name: str, phone: str, role: str, password: str) -> str:
    headers = {}
    path = "/api/auth/register"
    if role == "official":
        from app.db.session import AsyncSessionLocal
        from app.services.auth_service import create_access_token, create_user

        async with AsyncSessionLocal() as db:
            admin = await create_user(db, "Test administrator", uuid.uuid4().hex[:18],
                                      uuid.uuid4().hex, "admin", "en")
            headers = _auth(create_access_token(admin.id, admin.role, admin.name))
        path = "/api/auth/admin/users"
    resp = await client.post(
        path, headers=headers,
        json={"name": name, "phone": phone, "password": password, "role": role, "language": "en"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _wait_for_ai_processing(
    client: AsyncClient,
    official_token: str,
    report_id: str,
    *,
    timeout_sec: float = 45.0,
    poll_interval: float = 3.0,
) -> dict:
    """Poll official inbox until confidence_score and ai_assessment are populated."""
    deadline = time.monotonic() + timeout_sec
    last_status = None

    while time.monotonic() < deadline:
        resp = await client.get("/api/reports", headers=_auth(official_token))
        assert resp.status_code == 200, resp.text
        reports = resp.json()["data"]
        match = next((r for r in reports if r["id"] == report_id), None)
        if match:
            last_status = match
            ai = match.get("ai_assessment")
            if ai is not None and match["status"] == "under_review":
                return match
        await asyncio.sleep(poll_interval)

    pytest.fail(
        f"AI pipeline did not complete within {timeout_sec}s. "
        f"Last report state: {last_status}"
    )


@pytest.mark.asyncio
async def test_farmer_submit_ai_scoring_official_review(client: AsyncClient, db_session):
    """
    Full workflow: submit → AI scores → official verifies with audit trail.
    Uses a real image reused from MinIO (not newly generated).
    """
    demo_images = load_demo_images(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket=settings.minio_bucket_name,
        max_count=1,
    )
    assert demo_images, (
        "No usable demo images in MinIO. Run manual testing first or execute seed_demo_data.py."
    )
    _object_key, image_bytes = demo_images[0]

    suffix = uuid.uuid4().hex[:8]
    farmer_token = await _register(
        client,
        name="E2E Test Farmer",
        phone=f"ef{suffix}",  # max 20 chars (VARCHAR limit on users.phone)
        role="farmer",
        password="testpass123",
    )
    official_token = await _register(
        client,
        name="E2E Test Official",
        phone=f"eo{suffix}",
        role="official",
        password="testpass123",
    )

    # ── 1. Farmer submits loss report ────────────────────────────────────────
    submit_resp = await client.post(
        "/api/reports/submit",
        headers=_auth(farmer_token),
        data={
            "crop_type": "Wheat",
            "incident_type": "Flood",
            "village": "E2E Test Village",
            "district": "Ludhiana",
            "state": "Punjab",
            "lat": str(TEST_LAT),
            "lng": str(TEST_LNG),
            "incident_time": TEST_INCIDENT_TIME,
            "description": "E2E integration test — flood damage to wheat crop",
        },
        files={"file": ("e2e_evidence.jpg", image_bytes, "image/jpeg")},
    )
    assert submit_resp.status_code == 201, submit_resp.text
    submit_data = submit_resp.json()["data"]
    report_id = submit_data["id"]
    assert submit_data["status"] == "submitted"
    assert submit_data["confidence_score"] == 0.0

    # ── 2. Wait for Redis consumer + AI pipeline ─────────────────────────────
    report = await _wait_for_ai_processing(client, official_token, report_id)

    # ── 3. Assert AI scoring populated (no manual DB edits) ──────────────────
    assert report["confidence_score"] > 0, "confidence_score should be computed by AI pipeline"
    ai = report["ai_assessment"]
    assert ai is not None, "ai_assessment block must be present after processing"

    # Score breakdown fields exposed via API
    assert ai["quality_score"] > 0, "quality score (Q) should be populated from CV blur analysis"
    assert not {"crop_detected", "damage_type", "damage_percentage"}.intersection(ai)
    assert ai["weather_correlation"] is None or 0 <= ai["weather_correlation"] <= 100
    assert report["evidence_image_url"], "presigned evidence URL should be available"

    # Flood is CV-covered — should NOT have cv_mismatch_warning
    flag_types = {f["flag_type"] for f in ai.get("anomaly_flags", [])}
    assert "cv_mismatch_warning" not in flag_types, (
        "Flood is a CV-covered incident type; mismatch flag would indicate a regression"
    )

    # Status should reflect AI auto-verdict (under_review, auto_approved, or auto_rejected)
    assert report["status"] == "under_review"

    # ── 4. Official verifies the claim ───────────────────────────────────────
    verify_resp = await client.patch(
        f"/api/reports/{report_id}/status",
        headers=_auth(official_token),
        data={"status": "verified", "remarks": "E2E test — field inspection confirms flood damage."},
    )
    assert verify_resp.status_code == 200, verify_resp.text
    verify_data = verify_resp.json()["data"]
    assert verify_data["status"] == "verified"
    assert verify_data["remarks"] == "E2E test — field inspection confirms flood damage."

    # ── 5. Audit log contains both AI system entry and official action ───────
    result = await db_session.execute(
        select(CaseHistory)
        .where(CaseHistory.loss_report_id == uuid.UUID(report_id))
        .order_by(CaseHistory.timestamp.asc())
    )
    history = result.scalars().all()
    assert len(history) >= 2, "Expected AI system audit entry + official status change"

    statuses = [h.new_status for h in history]
    assert "verified" in statuses, "Official verification must appear in case_history"
    assert any(
        h.old_status == "submitted" for h in history
    ), "AI pipeline should write submitted → verdict audit entry"

    # ── 6. Official inbox reflects final status ──────────────────────────────
    inbox_resp = await client.get("/api/reports", headers=_auth(official_token))
    final = next(r for r in inbox_resp.json()["data"] if r["id"] == report_id)
    assert final["status"] == "verified"
    assert final["confidence_score"] == report["confidence_score"]


@pytest.mark.asyncio
async def test_official_can_reject_report(client: AsyncClient):
    """PATCH /api/reports/{id}/status with rejected — second half of review workflow."""
    demo_images = load_demo_images(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket=settings.minio_bucket_name,
        max_count=1,
    )
    if not demo_images:
        pytest.skip("No demo images in MinIO")

    _, image_bytes = demo_images[0]
    suffix = uuid.uuid4().hex[:8]

    farmer_token = await _register(
        client, name="Reject Farmer", phone=f"rf{suffix}", role="farmer", password="testpass123"
    )
    official_token = await _register(
        client, name="Reject Official", phone=f"ro{suffix}", role="official", password="testpass123"
    )

    submit_resp = await client.post(
        "/api/reports/submit",
        headers=_auth(farmer_token),
        data={
            "crop_type": "Rice",
            "incident_type": "Pest Outbreak",
            "village": "Reject Test Village",
            "district": "Amritsar",
            "state": "Punjab",
            "lat": "31.6340",
            "lng": "74.8723",
            "incident_time": datetime.now(UTC).isoformat(),
            "description": "E2E reject path test",
        },
        files={"file": ("reject_test.jpg", image_bytes, "image/jpeg")},
    )
    assert submit_resp.status_code == 201
    report_id = submit_resp.json()["data"]["id"]

    await _wait_for_ai_processing(client, official_token, report_id, timeout_sec=45.0)

    reject_resp = await client.patch(
        f"/api/reports/{report_id}/status",
        headers=_auth(official_token),
        data={"status": "rejected", "remarks": "E2E test — insufficient evidence of pest damage."},
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["data"]["status"] == "rejected"


async def test_login_and_role_boundaries(client):
    phone = uuid.uuid4().hex[:16]
    password = uuid.uuid4().hex
    farmer = await _register(client, name="Test farmer", phone=phone, role="farmer", password=password)
    login = await client.post("/api/auth/login", json={"phone": phone, "password": password})
    assert login.status_code == 200, login.text
    assert login.json()["data"]["role"] == "farmer"
    invalid = await client.post("/api/auth/login", json={"phone": phone, "password": "wrong"})
    assert invalid.status_code == 401
    forbidden = await client.get("/api/reports", headers=_auth(farmer))
    assert forbidden.status_code == 403
    official = await _register(client, name="Test official", phone=uuid.uuid4().hex[:16],
                               role="official", password=password)
    assert (await client.get("/api/reports", headers=_auth(official))).status_code == 200
    forbidden = await client.post("/api/auth/admin/users", headers=_auth(official),
        json={"phone": uuid.uuid4().hex[:16], "password": password, "name": "Test", "role": "admin"})
    assert forbidden.status_code == 403

    refresh = login.json()["data"]["refresh_token"]
    rotated = await client.post("/api/auth/refresh", json={"refresh_token": refresh})
    assert rotated.status_code == 200
    assert (await client.post("/api/auth/refresh", json={"refresh_token": refresh})).status_code == 401
    current = {"refresh_token": rotated.json()["data"]["refresh_token"]}
    assert (await client.post("/api/auth/logout", json=current)).status_code == 200
    assert (await client.post("/api/auth/refresh", json=current)).status_code == 401
