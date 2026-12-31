"""Service-free regression tests for the review pipeline and public outputs."""
import csv
import io
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest
from geoalchemy2.shape import from_shape
from openpyxl import load_workbook
from shapely.geometry import Point

from app.api import reports
from app.schemas.report import BatchExportDateRange
from app.services import certificate_service, export_service, weather_service
from app.services.pmfby_export_service import compile_pmfby_batch
from app.services.scoring_service import EvidenceChecks, inbox_key, report_checks, review_priority
from app.workers import ai_pipeline as worker

NOW = datetime(2026, 3, 1, tzinfo=UTC)


def claim(checks=None):
    return NS(
        id=uuid.uuid4(), incident_time=NOW, created_at=NOW, incident_type="Flood",
        confidence_score=None if checks is not None else 100, priority="low",
        evidence_checks=checks, status="submitted", anomaly_flags=[], case_history=[],
        location=from_shape(Point(77, 28), srid=4326), evidence=[], rgb_vari=None,
        farmer=NS(name="Test", phone="1234567890"), crop=NS(crop_type="Rice"),
        farm=NS(village="Village", district="District", state="State", area_acres=None,
                village_contact=None),
    )


@pytest.fixture
def pipeline(monkeypatch):
    db = MagicMock()
    db.scalar = AsyncMock(return_value=None)
    db.refresh = AsyncMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    cv = NS(quality_score=100, blur_score=300, perceptual_hash="abc", hash_embedding=[0]*64)
    monkeypatch.setattr(worker, "_fetch_image_from_minio", Mock(return_value=b"image"))
    monkeypatch.setattr(worker.cv_service, "analyse_image", AsyncMock(return_value=cv))
    monkeypatch.setattr(worker.cv_service, "find_duplicate", AsyncMock(return_value=None))
    monkeypatch.setattr(worker, "check_exif_geotag", Mock(return_value=NS(
        status=worker.ExifGeoStatus.NO_GPS, exif_lat=None, exif_lng=None)))
    monkeypatch.setattr(worker.scoring_service, "compute_rgb_vari", Mock(return_value=0.0))
    monkeypatch.setattr(weather_service, "fetch_weather_correlation", AsyncMock(return_value=None))
    return db


async def run(db, report, drone=None):
    await worker.run_ai_pipeline(db, report, "ground", 28, 77, drone)
    assert report.status == "under_review"
    assert report.confidence_score is None
    return report_checks(report)


async def test_perfect_photo_without_weather_or_vegetation(pipeline):
    report = claim({})
    checks = await run(pipeline, report)
    assert checks.display_values() == (
        "2/4", 100, "No duplicate detected", "Unavailable", "Unavailable"
    )
    assert report.priority == "medium"
    assert not checks.manual_check_needed
    assert "composite_score" not in report.evidence_checks


@pytest.mark.parametrize("drone, completed", [(None, 3), ("rgb", 4)])
async def test_measured_zero_counts_as_available(pipeline, drone, completed):
    weather_service.fetch_weather_correlation.return_value = weather_service.WeatherResult(
        0, 20, 0, "Normal", 0, "fixture", NOW
    )
    report = claim({})
    checks = await run(pipeline, report, drone)
    assert checks.weather == 0 and checks.completed == completed
    assert checks.vegetation == (0 if drone else None)
    assert report.priority == "medium"


async def test_pest_has_no_weather_check(pipeline):
    report = claim({})
    report.incident_type = "Pest Outbreak"
    checks = await run(pipeline, report)
    weather_service.fetch_weather_correlation.assert_not_called()
    assert checks.weather is None and not checks.errors
    assert report.priority == "medium"


@pytest.mark.parametrize("check", ["integrity", "weather", "photo_quality", "vegetation"])
async def test_error_requires_manual_check(pipeline, check):
    target = {
        "integrity": worker.cv_service.find_duplicate,
        "weather": weather_service.fetch_weather_correlation,
        "photo_quality": worker.cv_service.analyse_image,
        "vegetation": worker.scoring_service.compute_rgb_vari,
    }[check]
    target.side_effect = RuntimeError("isolated failure")
    report = claim({})
    checks = await run(pipeline, report, "rgb")
    assert checks.errors == [check] and getattr(checks, check) is None
    assert report.priority == "high" and checks.manual_check_needed
    if check == "photo_quality":
        assert checks.integrity is None
        worker.cv_service.find_duplicate.assert_not_called()


async def test_duplicate_overrides_weather_failure(pipeline):
    worker.cv_service.find_duplicate.return_value = NS(id=uuid.uuid4())
    weather_service.fetch_weather_correlation.side_effect = TimeoutError()
    report = claim({})
    checks = await run(pipeline, report)
    assert checks.integrity == "duplicate" and checks.completed == 2
    assert report.priority == "critical" and checks.manual_check_needed


def test_priority_and_shared_inbox():
    old, recent, pending, flagged = claim(), claim({"photo_quality": 0}), claim({}), claim()
    old.created_at = NOW.replace(day=2)
    recent.created_at = NOW.replace(day=3)
    flagged.anomaly_flags = [NS(severity="critical", flag_type="location_mismatch")]
    assert review_priority(old, None) == "medium"
    assert old.priority == "low" and old.confidence_score == 100
    assert report_checks(pending).manual_check_needed
    assert sorted([recent, pending, old, flagged], key=inbox_key) == [flagged, pending, old, recent]
    recent.created_at = NOW
    assert inbox_key(recent) < inbox_key(old)
    recent.case_history = [NS(old_status="pending_farmer_confirmation", new_status="submitted",
                              timestamp=NOW.replace(day=4))]
    assert inbox_key(old) < inbox_key(recent)


@pytest.mark.parametrize("historical", [True, False])
async def test_api_and_exports(historical, monkeypatch):
    snapshot = EvidenceChecks(photo_quality=100, integrity="no_duplicate_detected").model_dump()
    report = claim(None if historical else snapshot)
    report.status = "verified"
    report.weather_events = [NS(anomaly_score=100, created_at=NOW)]
    report.evidence = [NS(quality_score=100, file_url="photo")]
    monkeypatch.setattr(reports, "generate_presigned_get_url", lambda _: "offline")
    response = reports._build_report_out(report, report.farmer, report.farm, report.crop)
    assert response.historical == historical
    assert response.confidence_score == (100 if historical else None)
    assert response.ai_assessment.weather_correlation is None

    csv_rows = list(csv.reader(io.StringIO(
        export_service.generate_csv_export([report]).decode("utf-8-sig")
    )))
    xlsx = load_workbook(io.BytesIO(export_service.generate_xlsx_export([report])))
    for header, row in (csv_rows, list(xlsx.active.values)):
        values = dict(zip(header, row, strict=True))
        assert "Confidence Score" not in values
        assert values["Assessment"] == ("Historical" if historical else "Current")
        assert values["Checks completed"] == ("Unavailable" if historical else "2/4")
        assert values["Weather corroboration (0-100)"] == "Unavailable"
    pdf = certificate_service.generate_certificate_pdf(
        report, report.farmer, report.farm, report.crop, None
    )
    assert pdf.startswith(b"%PDF")

    db = MagicMock()
    result = MagicMock()
    result.scalars.return_value.all.return_value = [report]
    db.execute = AsyncMock(return_value=result)
    db.commit = AsyncMock()
    batch = await compile_pmfby_batch(
        db, state="State", district="District",
        date_range=BatchExportDateRange(start=NOW.date(), end=NOW.date()),
        exported_by=NS(id=uuid.uuid4()),
    )
    item = batch.claims[0]
    assert item.historical == historical and item.confidence_score is None
    assert item.weather_correlation is None
    assert item.evidence_checks == response.evidence_checks


async def test_all_checks_unavailable_and_critical_override(pipeline):
    worker.cv_service.analyse_image.side_effect = ValueError("could not decode")
    report = claim({})
    checks = await run(pipeline, report)
    assert checks.completed == 0 and report.priority == "high"
    assert checks.manual_check_needed
    assert checks.priority(True) == "critical"


async def test_unscored_pest_weather():
    result = await weather_service.fetch_weather_correlation(1, 1, NOW.date(), "Pest Outbreak")
    assert result is None
    assert weather_service._compute_anomaly_score("Pest Outbreak", 0, 0, 20) is None


async def test_historical_delivery_keeps_original_values(pipeline):
    report = claim()
    await worker.run_ai_pipeline(pipeline, report, "ground", 28, 77)
    assert report.confidence_score == 100 and report.priority == "low"
    assert report.evidence_checks is None


async def test_exif_parse_error_needs_manual_review(pipeline):
    worker.check_exif_geotag.return_value.status = worker.ExifGeoStatus.PARSE_ERR
    report = claim({})
    checks = await run(pipeline, report)
    assert checks.errors == ["location"]
    assert report.priority == "high"


async def test_geo_check_counts_are_independent_of_legacy_average():
    result = MagicMock()
    result.mappings.return_value.all.return_value = [{
        "district": "D", "village": "V", "centroid_lat": 20, "centroid_lng": 80,
        "report_count": 3, "dominant_incident_type": "Pest Outbreak", "historical_count": 1,
        "historical_average": 97, "photo_checks": 2, "integrity_checks": 1, "weather_checks": 0,
        "vegetation_checks": 0, "manual_checks": 1, "avg_rainfall": None,
        "avg_temperature": None, "avg_wind": None, "avg_anomaly": None, "event_type": None,
    }]
    db = NS(execute=AsyncMock(return_value=result))
    cluster = (await reports.get_geo_summary(db=db)).data[0]
    assert cluster.historical_count == 1
    assert cluster.weather.anomaly_score is None
    assert cluster.photo_checks == 2 and cluster.integrity_checks == 1
    assert cluster.weather_checks == cluster.vegetation_checks == 0
    assert cluster.manual_checks == 1


async def test_manual_review_with_missing_photo_preserves_other_checks(pipeline, monkeypatch):
    worker.cv_service.analyse_image.side_effect = ValueError("unreadable")
    report = claim({})
    await run(pipeline, report, "rgb")
    report.evidence = [NS(quality_score=None, file_url="photo")]
    monkeypatch.setattr(reports, "generate_presigned_get_url", lambda _: "offline")
    response = reports._build_report_out(report, report.farmer, report.farm, report.crop)
    assert response.manual_check_needed and response.priority == "high"
    assert response.ai_assessment is None
    assert response.evidence_checks.completed == 1
    assert response.evidence_checks.integrity is None
    assert response.evidence_checks.vegetation == 0
