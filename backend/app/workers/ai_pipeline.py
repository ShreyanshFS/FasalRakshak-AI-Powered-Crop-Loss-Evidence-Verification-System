"""Evaluate evidence for human review without predicting crop damage."""
import httpx
import logging
import uuid
from datetime import UTC, datetime, timedelta, timezone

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
from app.services.exif_service import check_exif_geotag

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
    """
    Full async AI pipeline. Called by the Redis Stream consumer
    after a loss_report_created event is received.

    drone_object_name: optional MinIO object key for a drone/multispectral
    capture (Phase 9). None for the large majority of reports that don't
    include one -- this function's behavior is completely unchanged in
    that case (ndvi_score stays None and compute_confidence runs its
    original 4-factor formula, per scoring_service.py).
    """
    # -- 1. Fetch image bytes from MinIO ------------------------------------
    image_bytes = _fetch_image_from_minio(object_name)

    # -- 1b. Fetch drone/multispectral image, if provided, and derive an
    # NDVI-range reading (Phase 9). Per the NDVI approach decision
    # (dev_plan.md E.2b), no confirmed multispectral/NIR hardware exists
    # yet, so this uses compute_rgb_vari() -- an RGB-only proxy vegetation
    # index -- rather than true NIR-based NDVI. ndvi_is_proxy=True is
    # threaded through so ScoreBreakdown (and anything built on it later)
    # can label this honestly as an approximation.
    ndvi_score: float | None = None
    ndvi_is_proxy = False
    if drone_object_name is not None:
        drone_image_bytes = _fetch_image_from_minio(drone_object_name)
        try:
            ndvi_score = scoring_service.compute_rgb_vari(drone_image_bytes)
            ndvi_is_proxy = True
            log.info(
                "Drone image processed for report %s (object=%s): "
                "RGB proxy VARI=%.4f (ndvi_is_proxy=True).",
                loss_report.id, drone_object_name, ndvi_score,
            )
        except (ValueError, OSError):
            # Malformed/undecodable drone image shouldn't fail the whole
            # pipeline -- fall back to no-NDVI scoring, same as if no
            # drone image had been submitted at all.
            log.warning(
                "Failed to compute VARI for drone image on report %s "
                "(object=%s) -- proceeding without NDVI component.",
                loss_report.id, drone_object_name,
            )
            ndvi_score = None
            ndvi_is_proxy = False

    # -- 2. CV analysis -------------------------------------------------------
    cv_result = await cv_service.analyse_image(image_bytes)

    # -- 3. Duplicate check via pgvector ---------------------------------------
    duplicate = await cv_service.find_duplicate(db, cv_result.hash_embedding)
    is_duplicate = duplicate is not None

    # -- 4. Persist Evidence record ----------------------------------------------
    # Phase H: re-run EXIF GPS extraction on the already-fetched image bytes so
    # the Evidence row stores the *camera* GPS coordinates (lat/lon from EXIF),
    # not just the farmer-entered form values. When GPS is absent or invalid the
    # Evidence columns stay as the farmer-reported lat/lon from the submit form
    # (same as before Phase H). AnomalyFlag rows for the geotag check were
    # already written synchronously in reports.py at upload time.
    exif_result = check_exif_geotag(
        image_bytes=image_bytes,
        farm_lat=lat,
        farm_lng=lon,
        tolerance_km=settings.exif_geotag_tolerance_km,
    )
    evidence_lat = exif_result.exif_lat if exif_result.exif_lat is not None else lat
    evidence_lng = exif_result.exif_lng if exif_result.exif_lng is not None else lon

    presigned_url = f"http://{settings.minio_endpoint}/{settings.minio_bucket_name}/{object_name}"
    evidence = Evidence(
        loss_report_id=loss_report.id,
        file_url=presigned_url,
        evidence_type="photo",
        latitude=evidence_lat,
        longitude=evidence_lng,
        captured_at=datetime.now(UTC),
        quality_score=cv_result.quality_score,
        perceptual_hash=cv_result.perceptual_hash,
        hash_embedding=cv_result.hash_embedding,
    )
    db.add(evidence)

    # -- 6. Fetch weather data ---------------------------------------------------
    incident_date = loss_report.incident_time.astimezone(timezone(timedelta(hours=5, minutes=30))).date()
    try:
        weather = await weather_service.fetch_weather_correlation(
            lat=lat,
            lon=lon,
            incident_date=incident_date,
            incident_type=loss_report.incident_type,
        )

        # -- 7. Persist WeatherEvent record --------------------------------------------
        weather_event = WeatherEvent(
            loss_report_id=loss_report.id,
            # BUGFIX: location was never set here (pre-existing, not related to
            # Phase 9 drone wiring) -- weather_events.location is NOT NULL in the
            # schema, so every single claim submission was silently failing at
            # db.commit() below, rolling back Evidence/AIAssessment/verdict too.
            location=from_shape(Point(lon, lat), srid=4326),
            rainfall_mm=weather.rainfall_mm,
            max_temperature=weather.max_temperature,
            wind_speed_kmh=weather.wind_speed_kmh,
            event_type=weather.event_type,
            anomaly_score=weather.anomaly_score,
            source=weather.source,
            timestamp=weather.timestamp,
            processed=True,
        )
        db.add(weather_event)

    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError) as exc:
        log.warning("Weather unavailable for report %s (%s)", loss_report.id, type(exc).__name__)
        weather = None

    # -- 8. Composite confidence score ---------------------------------------------
    score = scoring_service.compute_confidence(
        quality_score=cv_result.quality_score,
        weather_anomaly_score=weather.anomaly_score if weather else None,
        has_duplicate_flag=is_duplicate,
        ndvi_score=ndvi_score,
        ndvi_is_proxy=ndvi_is_proxy,
    )

    # -- 9. Collect anomaly flags -----------------------------------------------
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

    for flag in flags:
        db.add(flag)

    # -- Review priority ----------------------------------------------------
    has_critical = any(f.severity == "critical" for f in flags) or bool(await db.scalar(
        select(AnomalyFlag.id).where(
            AnomalyFlag.loss_report_id == loss_report.id, AnomalyFlag.severity == "critical"
        ).limit(1)
    ))
    loss_report.confidence_score = score.composite_score
    if ndvi_score is not None:
        # NUMERIC(5,4) column -- stores the raw NDVI-range reading (-1..1),
        # not the 0-100 ndvi_damage_score. ndvi_is_proxy itself isn't
        # persisted here since LossReport has no column for it yet (per
        # dev_plan.md, only drone_image_url/ndvi_score exist) -- flagging
        # this so the proxy-vs-real distinction isn't silently lost if
        # this ever needs to be surfaced to officials later.
        loss_report.ndvi_score = round(ndvi_score, 4)
    loss_report.priority = scoring_service.derive_priority(score.composite_score, has_critical)

    await db.refresh(loss_report, attribute_names=["status"], with_for_update=True)
    if loss_report.status != "submitted":
        await db.commit()
        return
    verdict = "under_review"
    loss_report.status = verdict
    reason = "Evidence checks completed. An official must review the claim."

    # Write audit entry to case history
    case_entry = CaseHistory(
        loss_report_id=loss_report.id,
        changed_by=None,          # system action -- no human user
        old_status="submitted",
        new_status=verdict,
        remarks=reason,
    )
    db.add(case_entry)

    await db.commit()
