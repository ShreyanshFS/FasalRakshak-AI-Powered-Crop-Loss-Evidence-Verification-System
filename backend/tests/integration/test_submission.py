"""Exercise the real multipart, Redis, object storage and review paths."""
import asyncio
import uuid

import httpx
import pytest
from sqlalchemy import select, func

from app.config import settings
from app.models.evidence import Evidence
from app.models.loss_report import LossReport
from tests.helpers.demo_images import load_demo_images
from tests.integration.test_e2e_report_workflow import _auth, _register, _wait_for_ai_processing

pytestmark = pytest.mark.integration


async def test_retry_and_certificate(client, db_session):
    async def account(role):
        return _auth(await _register(client, name="Integration", role=role,
            phone=uuid.uuid4().hex[:16], password=uuid.uuid4().hex))

    farmer, other, official = [await account(role) for role in ("farmer", "farmer", "official")]
    images = load_demo_images(endpoint=settings.minio_endpoint, access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key, bucket=settings.minio_bucket_name, max_count=2)
    assert images, "Provide authorized test evidence"
    data = dict(crop_type="Wheat", incident_type="Flood", village="Integration", district="Ludhiana",
                state="Punjab", lat="30.901", lng="75.8573", incident_time="2025-07-15T10:30:00+00:00",
                submission_id=uuid.uuid4().hex)

    async def submit(content):
        return await client.post("/api/reports/submit", headers=farmer, data=data,
            files={"file": ("field.jpg", content, "image/jpeg")})

    data["description"] = "x" * 2000
    assert (await submit(images[-1][1])).status_code == 422
    data.pop("description")
    assert (await submit(b"invalid")).status_code == 422
    assert (await submit(bytes(settings.max_upload_size_bytes + 1))).status_code == 413
    assert not await db_session.scalar(select(LossReport).filter_by(submission_id=data["submission_id"]))
    first, second = await asyncio.gather(submit(images[-1][1]), submit(images[-1][1]))
    assert first.status_code == second.status_code == 201
    from app.models.farm import Farm
    submitted = await db_session.scalar(select(LossReport).filter_by(submission_id=data["submission_id"]))
    assert (await db_session.get(Farm, submitted.farm_id)).area_acres is None
    rid = first.json()["data"]["id"]
    assert second.json()["data"]["id"] == rid
    report = await _wait_for_ai_processing(client, official["Authorization"].split()[1], rid)
    assert report["status"] == "under_review"
    signed_url = report["evidence_image_url"]
    async with httpx.AsyncClient(trust_env=False) as storage:
        unsigned = await storage.get(signed_url.split("?", 1)[0])
        assert unsigned.status_code == 403
        photo = await storage.get(signed_url)
        assert photo.status_code == 200
        assert photo.content == images[-1][1]
    # Redeliver the actual stream payload, as after a crash before acknowledgement.
    from app.services.redis_client import get_redis_client
    from app.workers.consumer import _process_message
    redis = get_redis_client()
    messages = await redis.xrevrange(settings.redis_stream_name, count=100)
    mid, fields = next((mid, fields) for mid, fields in messages if fields["loss_report_id"] == rid)
    await _process_message(redis, mid.encode(), {k.encode(): v.encode() for k, v in fields.items()})
    assert await db_session.scalar(select(func.count()).select_from(Evidence)
                                   .filter_by(loss_report_id=uuid.UUID(rid))) == 1
    url = f"/api/reports/{rid}/certificate"
    assert (await client.get(url, headers=farmer)).status_code == 400
    decision = await client.patch(f"/api/reports/{rid}/status", headers=official,
                                  data={"status": "verified", "remarks": "Reviewed by official"})
    assert decision.status_code == 200
    assert (await client.get(url, headers=other)).status_code == 403
    pdf = await client.get(url, headers=farmer)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert (await client.get("/api/reports/geo-summary", headers=official)).status_code == 200
    for fmt in ("csv", "xlsx"):
        export = await client.get("/api/reports/export?format=" + fmt, headers=official)
        assert export.status_code == 200 and export.content

    from app.services.auth_service import create_access_token, create_user
    admin = await create_user(db_session, "Administrator", uuid.uuid4().hex[:16],
                              uuid.uuid4().hex, "admin", "en")
    auth = _auth(create_access_token(admin.id, admin.role, admin.name))
    batch = {"state": "Punjab", "district": "Ludhiana",
             "date_range": {"start": "2025-07-15", "end": "2025-07-15"}}
    path = "/api/reports/batch-export"
    assert (await client.post(path, headers=official, json=batch)).status_code == 403
    result = await client.post(path, headers=auth, json=batch)
    assert result.status_code == 200
    assert rid in {claim["claim_id"] for claim in result.json()["data"]["claims"]}
    repeated = await client.post(path, headers=auth, json=batch)
    assert repeated.json()["data"]["claim_count"] == 0
    history = await client.get("/api/reports/me", headers=farmer)
    assert history.json()["data"][0]["review_remarks"] == "Reviewed by official"


async def test_health_and_cors(client):
    assert (await client.get("/")).status_code == 200
    assert (await client.get("/ready")).json()["ready"]
    for origin, expected in [(settings.cors_origins.split(",")[0], 200), ("https://untrusted.invalid", 400)]:
        result = await client.options("/api/reports", headers={
            "Origin": origin, "Access-Control-Request-Method": "GET",
        })
        assert result.status_code == expected


async def test_login_lockout_is_scoped_to_one_identifier(client):
    assert settings.app_env == "test"

    async def request(phone):
        return await client.post("/api/auth/login", json={"phone": phone, "password": uuid.uuid4().hex})

    identifier = uuid.uuid4().hex[:16]
    for _ in range(settings.login_fail_limit):
        assert (await request(identifier)).status_code == 401
    locked = await request(identifier)
    assert locked.status_code == 429
    assert int(locked.headers["retry-after"]) > 0
    assert (await request(uuid.uuid4().hex[:16])).status_code == 401
