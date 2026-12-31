"""
AI Processing Pipeline Worker — orchestrates CV + Weather + Scoring per ARCHITECTURE.md.
Consumed by the Redis Stream consumer group.

Pipeline (per the sequence diagram in ARCHITECTURE.md):
  1. Fetch evidence image bytes from MinIO.
  2. Run CV analysis (blur, pHash, MobileNetV3).
  3. Duplicate check via pgvector.
  4. Persist Evidence record.
  5. Persist AIAssessment record.
  6. Fetch weather from Open-Meteo.
  7. Persist WeatherEvent record.
  8. Compute composite confidence score.
  9. Collect anomaly flags.
  10. Update LossReport.confidence_score, .priority.
"""
from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from minio import Minio
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.ai_assessment import AIAssessment
from app.models.anomaly_flag import AnomalyFlag
from app.models.case_history import CaseHistory
from app.models.evidence import Evidence
from app.models.loss_report import LossReport
from app.models.weather_event import WeatherEvent
from app.services import cv_service, scoring_service, weather_service

log = logging.getLogger(__name__)

# Maps each canonical incident_type to its CV model coverage level.
# The MobileNetV3-Small model has 9 classes: Wheat/Rice/Cotton × Healthy/Flood/Pest variants.
# Types marked False have NO dedicated trained class — the model will predict the nearest pixel
# match, which is unreliable. Officials see a cv_mismatch_warning anomaly flag in these cases.
_CV_COVERAGE: dict[str, bool] = {
    "Flood":         True,   # Wheat_Submerged, Rice_Inundated
    "Pest Outbreak": True,   # Rice_Blight, Cotton_Boll_Rot (partial)
    "Drought":       False,  # No trained class
    "Hail":          False,  # No trained class (Cotton_Defoliated is a stretch)
    "Fire":          False,  # No trained class
    "Frost":         False,  # No trained class
    "Cyclone":       False,  # No trained class
    "Landslide":     False,  # No trained class
}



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
) -> None:
    """
    Full async AI pipeline. Called by the Redis Stream consumer
    after a loss_report_created event is received.
    """
    # ── 1. Fetch image bytes from MinIO ─────────────────────────────────────
    image_bytes = _fetch_image_from_minio(object_name)

    # ── 2. CV analysis ───────────────────────────────────────────────────────
    cv_result = await cv_service.analyse_image(image_bytes)

    # ── 3. Duplicate check via pgvector ─────────────────────────────────────
    duplicate = await cv_service.find_duplicate(db, cv_result.hash_embedding)
    is_duplicate = duplicate is not None

    # ── 4. Persist Evidence record ───────────────────────────────────────────
    presigned_url = f"http://{settings.minio_endpoint}/{settings.minio_bucket_name}/{object_name}"
    evidence = Evidence(
        loss_report_id=loss_report.id,
        file_url=presigned_url,
        evidence_type="photo",
        latitude=lat,
        longitude=lon,
        captured_at=datetime.now(UTC),
        quality_score=cv_result.quality_score,
        perceptual_hash=cv_result.perceptual_hash,
        hash_embedding=cv_result.hash_embedding,
    )
    db.add(evidence)

    # ── 5. Persist AIAssessment record ───────────────────────────────────────
    ai_assessment = AIAssessment(
        loss_report_id=loss_report.id,
        crop_prediction=cv_result.predicted_class,
        damage_type=cv_result.damage_type,
        damage_percentage=cv_result.damage_percentage,
        confidence=round(cv_result.vision_confidence * 100.0, 2),
        model_version=settings.cv_model_version,
    )
    db.add(ai_assessment)

    # ── 6. Fetch weather data ────────────────────────────────────────────────
    incident_date = loss_report.incident_time.date()
    weather = await weather_service.fetch_weather_correlation(
        lat=lat,
        lon=lon,
        incident_date=incident_date,
        incident_type=loss_report.incident_type,
    )

    # ── 7. Persist WeatherEvent record ───────────────────────────────────────
    weather_event = WeatherEvent(
        location=from_shape(Point(lon, lat), srid=4326),
        processed=True,  # Claim observation, not a new regional weather alert.
        loss_report_id=loss_report.id,
        rainfall_mm=weather.rainfall_mm,
        max_temperature=weather.max_temperature,
        wind_speed_kmh=weather.wind_speed_kmh,
        event_type=weather.event_type,
        anomaly_score=weather.anomaly_score,
        source=weather.source,
        timestamp=weather.timestamp,
    )
    db.add(weather_event)

    # ── 8. Composite confidence score ────────────────────────────────────────
    score = scoring_service.compute_confidence(
        quality_score=cv_result.quality_score,
        vision_confidence_0_to_1=cv_result.vision_confidence,
        weather_anomaly_score=weather.anomaly_score,
        has_duplicate_flag=is_duplicate,
    )

    # ── 9. Collect anomaly flags ─────────────────────────────────────────────
    flags: list[AnomalyFlag] = []

    if cv_result.blur_score < settings.blur_threshold:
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

    if is_duplicate and duplicate is not None:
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

    # Warn when the CV model has no trained class for the reported incident_type.
    # The model still produces a prediction (nearest pixel match) but it is unreliable.
    # Officials should weight the weather correlation score more heavily in these cases.
    if not _CV_COVERAGE.get(loss_report.incident_type, True):
        flags.append(AnomalyFlag(
            loss_report_id=loss_report.id,
            flag_type="cv_mismatch_warning",
            severity="warning",
            reason=(
                f"The CV model (MobileNetV3-Small, 9 classes: Wheat/Rice/Cotton damage variants) "
                f"has no trained class for incident type '{loss_report.incident_type}'. "
                f"CV prediction '{cv_result.damage_type}' is the nearest pixel match and may be "
                f"unreliable. Weight weather correlation score more heavily for this report."
            ),
            score=cv_result.vision_confidence,
        ))
        log.warning(
            "CV model mismatch: incident_type='%s' has no trained class. "
            "CV predicted '%s' (confidence=%.2f) — experimental: damage model untrained.",
            loss_report.incident_type, cv_result.damage_type, cv_result.vision_confidence,
        )

    for flag in flags:
        db.add(flag)

    # ── 10. Official review ─────────────────────────────────────────────────
    has_critical = any(f.severity == "critical" for f in flags)
    loss_report.confidence_score = score.composite_score
    loss_report.priority = scoring_service.derive_priority(score.composite_score, has_critical)

    loss_report.status = "under_review"
    reason = (
        f"Confidence score {score.composite_score:.2f}/100 "
        f"({scoring_service.SCORE_LABEL}). An official must review the claim."
    )

    # Write audit entry to case history
    case_entry = CaseHistory(
        loss_report_id=loss_report.id,
        changed_by=None,          # system action — no human user
        old_status="submitted",
        new_status=loss_report.status,
        remarks=reason,
    )
    db.add(case_entry)

    await db.commit()
