"""Evaluate evidence for human review without predicting crop damage."""
import logging
from datetime import UTC, datetime

from geoalchemy2.shape import from_shape
from minio import Minio
from shapely.geometry import Point
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.anomaly_flag import AnomalyFlag
from app.models.case_history import CaseHistory
from app.models.evidence import Evidence
from app.models.loss_report import LossReport
from app.models.weather_event import WeatherEvent
from app.services import cv_service, scoring_service, weather_service
from app.services.report_dates import local_time
from app.services.exif_service import ExifGeoStatus, check_exif_geotag

log = logging.getLogger(__name__)

def _fetch_image_from_minio(object_name: str) -> bytes:
    client = Minio(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=settings.minio_secure,
    )
    response = client.get_object(settings.minio_bucket_name, object_name)
    data = response.read()
    response.close()
    response.release_conn()
    return data


async def run_ai_pipeline(
    db: AsyncSession,
    loss_report: LossReport,
    object_name: str,
    lat: float,
    lon: float,
    drone_object_name: str | None = None,
) -> None:
    """Run independent checks, keeping unavailable signals separate from errors."""
    errors: list[scoring_service.Check] = []
    cv_result = None
    duplicate = None
    integrity = None
    vari = None
    weather_score = None

    def failed(check: scoring_service.Check):
        errors.append(check)
        log.warning("Evidence check %s failed for report %s", check, loss_report.id)

    image_bytes = _fetch_image_from_minio(object_name)
    try:
        cv_result = await cv_service.analyse_image(image_bytes)
    except Exception:
        failed("photo_quality")

    if cv_result is not None:
        try:
            # Isolate SQL errors so a failed similarity query does not abort the report.
            async with db.begin_nested():
                duplicate = await cv_service.find_duplicate(db, cv_result.hash_embedding)
            integrity = "duplicate" if duplicate is not None else "no_duplicate_detected"
        except Exception:
            failed("integrity")

    if drone_object_name:
        try:
            vari = round(scoring_service.compute_rgb_vari(
                _fetch_image_from_minio(drone_object_name)
            ), 4)
        except Exception:
            failed("vegetation")

    # Upload-time GPS flags are already recorded. Preserve submitted coordinates
    # if the photo could not be read.
    evidence_lat, evidence_lng = lat, lon
    if cv_result is not None:
        try:
            exif_result = check_exif_geotag(
                image_bytes=image_bytes, farm_lat=lat, farm_lng=lon,
                tolerance_km=settings.exif_geotag_tolerance_km,
            )
        except Exception:
            failed("location")
        else:
            if exif_result.status == ExifGeoStatus.PARSE_ERR:
                errors.append("location")
            if exif_result.exif_lat is not None and exif_result.exif_lng is not None:
                evidence_lat, evidence_lng = exif_result.exif_lat, exif_result.exif_lng

    presigned_url = f"http://{settings.minio_endpoint}/{settings.minio_bucket_name}/{object_name}"
    evidence = Evidence(
        loss_report_id=loss_report.id,
        file_url=presigned_url,
        evidence_type="photo",
        latitude=evidence_lat,
        longitude=evidence_lng,
        captured_at=datetime.now(UTC),
        quality_score=cv_result.quality_score if cv_result else None,
        perceptual_hash=cv_result.perceptual_hash if cv_result else None,
        hash_embedding=cv_result.hash_embedding if cv_result else None,
    )
    db.add(evidence)

    # A regional draft trigger is not a claim-specific weather observation.
    if loss_report.incident_type != "Pest Outbreak":
        incident_date = local_time(loss_report.incident_time).date()
        try:
            weather = await weather_service.fetch_weather_correlation(
                lat=lat, lon=lon, incident_date=incident_date,
                incident_type=loss_report.incident_type,
            )
        except Exception:
            failed("weather")
        else:
            if weather is not None:
                weather_score = weather.anomaly_score
                db.add(WeatherEvent(
                    loss_report_id=loss_report.id,
                    location=from_shape(Point(lon, lat), srid=4326),
                    rainfall_mm=weather.rainfall_mm,
                    max_temperature=weather.max_temperature,
                    wind_speed_kmh=weather.wind_speed_kmh,
                    event_type=weather.event_type,
                    anomaly_score=weather_score,
                    source=weather.source,
                    timestamp=weather.timestamp,
                    processed=True,
                ))

    checks = scoring_service.EvidenceChecks(
        photo_quality=cv_result.quality_score if cv_result else None,
        integrity=integrity, weather=weather_score, vegetation=vari, errors=errors,
    )

    # Keep adverse findings separate from unavailable checks.
    flags: list[AnomalyFlag] = []

    if cv_result and cv_result.blur_score < settings.blur_threshold:
        flags.append(AnomalyFlag(
            loss_report_id=loss_report.id,
            flag_type="blur_warning",
            severity="warning",
            reason=(
                f"Image Laplacian variance ({cv_result.blur_score:.1f}) is below the "
                f"blur threshold ({settings.blur_threshold}). Manual re-inspection recommended."
            ),
            score=cv_result.blur_score,
        ))

    if integrity == "duplicate":
        flags.append(AnomalyFlag(
            loss_report_id=loss_report.id,
            flag_type="image_duplicate",
            severity="critical",
            reason=(
                f"Perceptual hash ({cv_result.perceptual_hash}) matches a previously submitted "
                f"evidence image (ID: {duplicate.id}). Possible fraudulent reuse."
            ),
            score=0.0,
        ))

    for flag in flags:
        db.add(flag)

    # -- Review priority ----------------------------------------------------
    has_critical = any(f.severity == "critical" for f in flags) or bool(await db.scalar(
        select(AnomalyFlag.id).where(
            AnomalyFlag.loss_report_id == loss_report.id, AnomalyFlag.severity == "critical"
        ).limit(1)
    ))
    # Do not replace historical scores or priorities on legacy deliveries.
    if loss_report.confidence_score is None or loss_report.evidence_checks is not None:
        loss_report.evidence_checks = checks.model_dump()
        if loss_report.confidence_score is None:
            loss_report.priority = checks.priority(has_critical)
    if drone_object_name:
        loss_report.drone_image_url = drone_object_name
        loss_report.rgb_vari = vari

    await db.refresh(loss_report, attribute_names=["status"], with_for_update=True)
    if loss_report.status != "submitted":
        await db.flush()
        return
    verdict = "under_review"
    loss_report.status = verdict
    reason = "Evidence processing finished. An official must review the claim."

    # Write audit entry to case history
    case_entry = CaseHistory(
        loss_report_id=loss_report.id,
        changed_by=None,          # system action -- no human user
        old_status="submitted",
        new_status=verdict,
        remarks=reason,
    )
    db.add(case_entry)

    await db.flush()
