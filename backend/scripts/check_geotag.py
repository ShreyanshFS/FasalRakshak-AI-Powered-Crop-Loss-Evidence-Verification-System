"""Exercise the real review queue with a permitted GPS-tagged JPEG, on an isolated test stack."""
import asyncio
import sys
import uuid
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.config import settings
from app.services.exif_service import check_exif_geotag, ExifGeoStatus
from tests.integration.test_e2e_report_workflow import (
    TEST_LAT, TEST_LNG, TEST_INCIDENT_TIME, _auth, _register, _wait_for_ai_processing,
)


async def check(path: Path):
    if settings.app_env != "test" or settings.notification_dispatch_enabled:
        raise RuntimeError("Requires the local test environment with SMS disabled")
    photo = path.read_bytes()
    gps = check_exif_geotag(photo, TEST_LAT, TEST_LNG, settings.exif_geotag_tolerance_km)
    assert gps.status == ExifGeoStatus.MISMATCH, "Use a geotagged photo outside the test farm"
    assert check_exif_geotag(photo, gps.exif_lat, gps.exif_lng, 5).status == ExifGeoStatus.MATCH

    async with app.router.lifespan_context(app), AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        async def token(role):
            return await _register(client, role=role, phone=uuid.uuid4().hex[:16],
                                   password=uuid.uuid4().hex, name="EXIF integration test")

        farmer, official = await token("farmer"), await token("official")
        response = await client.post("/api/reports/submit", headers=_auth(farmer),
            data=dict(crop_type="Wheat", incident_type="Flood", district="Ludhiana",
                      state="Punjab", village="Integration", lat=str(TEST_LAT), lng=str(TEST_LNG),
                      incident_time=TEST_INCIDENT_TIME, submission_id=uuid.uuid4().hex),
            files={"file": ("gps.jpg", photo, "image/jpeg")})
        assert response.status_code == 201, response.status_code
        report = await _wait_for_ai_processing(client, official, response.json()["data"]["id"])
        assert report["priority"] == "critical" and report["status"] == "under_review"
        flags = report["ai_assessment"]["anomaly_flags"]
        assert any(f["flag_type"] == "location_mismatch" and f["score"] == gps.distance_km for f in flags)
        async with AsyncClient() as browser:
            url = report["evidence_image_url"]
            assert (await browser.get(url.split("?")[0])).status_code == 403
            assert (await browser.get(url)).content == photo
        print("GPS match, mismatch, reviewer flag and private storage checks passed")


if __name__ == "__main__":
    asyncio.run(check(Path(sys.argv[1])))
