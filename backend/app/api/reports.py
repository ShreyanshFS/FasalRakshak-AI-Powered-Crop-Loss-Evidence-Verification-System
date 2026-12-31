"""
Loss Report endpoints -- exactly per API_SPECIFICATION.md + ERROR_HANDLING.md.

GET  /api/reports                     -- Official inbox (official | admin)
GET  /api/reports/geo-summary         -- GIS cluster summary for the map (official | admin)
POST /api/reports/submit              -- Farmer submits a new loss report (farmer)
PATCH /api/reports/{report_id}/status -- Official updates claim status (official | admin)
"""
from __future__ import annotations

import io
import logging
import uuid
from datetime import UTC, datetime
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from geoalchemy2.shape import from_shape
from PIL import Image, UnidentifiedImageError
from shapely.geometry import Point
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, require_role
from app.config import settings
from app.db.session import get_db
from app.models.anomaly_flag import AnomalyFlag
from app.models.case_history import CaseHistory
from app.models.crop import Crop
from app.models.farm import Farm
from app.models.loss_report import LossReport
from app.models.user import User
from app.models.village_contact import VillageContact
from app.schemas.common import StandardResponse
from app.schemas.geo import GeoCluster, WeatherSummary
from app.schemas.report import (
    AIAssessmentOut,
    BatchExportRequest,
    BatchExportResponse,
    AnomalyFlagOut,
    LocationOut,
    LossReportOut,
    ReportSubmitResponse,
)
from app.services.draft_claim_service import DRAFT_STATUS
from app.services.certificate_service import generate_certificate_pdf
from app.services.exif_service import ExifGeoStatus, check_exif_geotag
from app.services.export_service import generate_csv_export, generate_xlsx_export
from app.services.report_dates import date_filters, local_time
from app.services.scoring_service import EvidenceChecks, inbox_key, report_checks, review_priority
from app.services.storage_service import generate_presigned_get_url, upload_bytes

router = APIRouter(prefix="/reports", tags=["Loss Reports"])
log = logging.getLogger(__name__)

TRANSITIONS = {
    "under_review": {"verified", "rejected", "more_info_required"},
    "more_info_required": {"under_review"},
}
VALID_STATUSES = set.union(*TRANSITIONS.values())

CERTIFICATE_ELIGIBLE_STATUSES = {"verified"}

# Canonical incident types -- must match the farmer dropdown and GIS map legend exactly.
# CV model coverage: Flood/Pest are partially covered; Drought/Hail/Fire/Frost/Cyclone/Landslide
# are not explicitly modelled -- the CV pipeline runs on pixels only and ignores incident_type.
# See ai_pipeline.py for the cv_mismatch_warning anomaly flag.
VALID_INCIDENT_TYPES = {
    "Flood",
    "Drought",
    "Pest Outbreak",
    "Hail",
    "Fire",
    "Frost",
    "Cyclone",
    "Landslide",
}

# Phase 9 -- drone/multispectral image content types. TIFF is included since
# genuine multispectral captures are commonly delivered as multi-band TIFFs.
VALID_DRONE_CONTENT_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp", "image/tiff"}


def _build_report_out(report: LossReport, farmer: User, farm: Farm, crop: Crop) -> LossReportOut:
    """
    Assembles the LossReportOut response shape defined in API_SPECIFICATION.md,
    including the embedded ai_assessment block if assessments exist.
    """
    from geoalchemy2.shape import to_shape
    point = to_shape(report.location)

    checks = report_checks(report)
    flags_out = [
        AnomalyFlagOut(
            flag_type=f.flag_type, severity=f.severity, reason=f.reason,
            score=float(f.score) if f.score is not None else None,
        )
        for f in report.anomaly_flags
    ]
    # The legacy ai_assessment contract requires a real quality measurement.
    quality = checks.photo_quality if checks else (
        report.evidence[0].quality_score if report.evidence else None
    )
    ai_out = None
    if quality is not None:
        ai_out = AIAssessmentOut(
            quality_score=float(quality),
            rgb_vari=checks.vegetation if checks else report.rgb_vari,
            weather_correlation=checks.weather if checks else None,
            anomaly_flags=flags_out,
        )

    # Latest evidence image URL
    image_url = None
    if report.evidence:
        obj_name = report.evidence[0].file_url.split(f"{settings.minio_bucket_name}/")[-1]
        try:
            image_url = generate_presigned_get_url(obj_name)
        except Exception:
            # 5.4.5: don't leak the raw internal MinIO object URL to the client --
            # log it server-side and return None so the frontend can handle a
            # missing image gracefully instead of receiving an internal path.
            log.exception("Failed to generate presigned URL for evidence on report %s", report.id)
            image_url = None

    return LossReportOut(
        id=report.id,
        farmer_name=farmer.name,
        farmer_phone=farmer.phone,
        village=farm.village,
        district=farm.district,
        state=farm.state,
        crop_type=crop.crop_type,
        incident_type=report.incident_type,
        incident_time=report.incident_time,
        review_remarks=next((entry.remarks for entry in sorted(
            report.case_history, key=lambda item: item.timestamp, reverse=True
        ) if entry.changed_by and entry.old_status != entry.new_status), None),
        status=report.status,
        priority=review_priority(report, checks),
        confidence_score=report.confidence_score if checks is None else None,
        evidence_checks=checks,
        historical=checks is None,
        manual_check_needed=checks.manual_check_needed if checks else False,
        anomaly_flags=flags_out,
        location=LocationOut(lat=point.y, lng=point.x),
        evidence_image_url=image_url,
        ai_assessment=ai_out,
    )


@router.get("/geo-summary", response_model=StandardResponse[list[GeoCluster]])
async def get_geo_summary(
    _current_user: User = Depends(require_role("official", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """
    GET /api/reports/geo-summary -- Aggregated GIS cluster data for the map view.

    Groups loss_reports by (farm.district, farm.village), computes:
      - PostGIS centroid of all report locations in the cluster
      - Dominant incident_type (mode)
      - Separate counts of historical claims and completed evidence checks
      - Average rainfall_mm, anomaly_score from weather_events
    Returns real weather data -- never placeholders.
    """
    sql = text("""
        WITH cluster_base AS (
            SELECT
                f.district,
                f.village,
                COUNT(lr.id)                                          AS report_count,
                AVG(lr.confidence_score) FILTER (WHERE lr.evidence_checks IS NULL)
                    AS historical_average,
                COUNT(*) FILTER (WHERE lr.evidence_checks IS NULL) AS historical_count,
                COUNT(lr.evidence_checks ->> 'photo_quality') AS photo_checks,
                COUNT(lr.evidence_checks ->> 'integrity') AS integrity_checks,
                COUNT(lr.evidence_checks ->> 'weather') AS weather_checks,
                COUNT(lr.evidence_checks ->> 'vegetation') AS vegetation_checks,
                COUNT(*) FILTER (WHERE (lr.evidence_checks ->> 'manual_check_needed')::boolean)
                    AS manual_checks,
                ST_Y(ST_AsText(ST_Centroid(ST_Collect(lr.location)))::geometry) AS centroid_lat,
                ST_X(ST_AsText(ST_Centroid(ST_Collect(lr.location)))::geometry) AS centroid_lng,
                AVG(we.rainfall_mm)                                   AS avg_rainfall,
                AVG(we.max_temperature)                               AS avg_temperature,
                AVG(we.wind_speed_kmh)                                AS avg_wind,
                AVG((lr.evidence_checks ->> 'weather')::numeric) AS avg_anomaly,
                -- Pick the most recent event_type as representative
                (SELECT we2.event_type
                 FROM weather_events we2
                 JOIN loss_reports lr2 ON we2.loss_report_id = lr2.id
                 JOIN farms f2 ON lr2.farm_id = f2.id
                 WHERE lr2.status <> 'pending_farmer_confirmation'
                   AND lr2.evidence_checks ->> 'weather' IS NOT NULL
                   AND f2.district = f.district AND f2.village = f.village
                 ORDER BY we2.timestamp DESC LIMIT 1
                ) AS event_type,
                -- Dominant incident_type by count
                (SELECT lr3.incident_type
                 FROM loss_reports lr3
                 JOIN farms f3 ON lr3.farm_id = f3.id
                 WHERE lr3.status <> 'pending_farmer_confirmation' AND f3.district = f.district AND f3.village = f.village
                 GROUP BY lr3.incident_type
                 ORDER BY COUNT(*) DESC LIMIT 1
                ) AS dominant_incident_type
            FROM loss_reports lr
            JOIN farms f ON lr.farm_id = f.id
            LEFT JOIN LATERAL (
                SELECT * FROM weather_events WHERE loss_report_id = lr.id
                  AND lr.evidence_checks ->> 'weather' IS NOT NULL
                ORDER BY (anomaly_score IS NOT NULL) DESC, created_at DESC LIMIT 1
            ) we ON TRUE
            WHERE lr.status <> 'pending_farmer_confirmation'
            GROUP BY f.district, f.village
        )
        SELECT *
        FROM cluster_base
        ORDER BY report_count DESC
    """)

    result = await db.execute(sql)
    rows = result.mappings().all()

    clusters: list[GeoCluster] = []
    for row in rows:
        rainfall = float(row["avg_rainfall"]) if row["avg_rainfall"] is not None else None
        anomaly  = float(row["avg_anomaly"])  if row["avg_anomaly"]  is not None else None

        # Build human-readable weather causality narrative from real data
        if rainfall is not None and anomaly is not None:
            if anomaly >= 70 and rainfall >= 50:
                narrative = (
                    f"Matches heavy rainfall event: {rainfall:.1f}mm recorded -- "
                    "review against the field evidence."
                )
            elif anomaly >= 40:
                narrative = (
                    f"Moderate weather anomaly detected ({anomaly:.0f}% correlation) -- "
                    "possible causality. Manual cross-check recommended."
                )
            else:
                narrative = (
                    f"No significant weather anomaly found (score: {anomaly:.0f}%) -- "
                    "flag for manual field inspection."
                )
        else:
            narrative = "Weather data unavailable for this cluster."

        clusters.append(GeoCluster(
            cluster_id=f"{row['district']}::{row['village']}",
            district=row["district"],
            village=row["village"],
            lat=float(row["centroid_lat"]),
            lng=float(row["centroid_lng"]),
            report_count=int(row["report_count"]),
            dominant_incident_type=row["dominant_incident_type"] or "Unknown",
            # Deprecated numeric field, never consumed by the map. No new scores.
            avg_confidence_score=(round(float(row["historical_average"]), 1)
                                  if row["historical_average"] is not None else -1),
            historical_count=row["historical_count"],
            photo_checks=row["photo_checks"],
            integrity_checks=row["integrity_checks"],
            weather_checks=row["weather_checks"],
            vegetation_checks=row["vegetation_checks"],
            manual_checks=row["manual_checks"],
            weather=WeatherSummary(
                rainfall_mm=rainfall,
                max_temperature=float(row["avg_temperature"]) if row["avg_temperature"] is not None else None,
                wind_speed_kmh=float(row["avg_wind"]) if row["avg_wind"] is not None else None,
                anomaly_score=anomaly,
                event_type=row["event_type"],
                correlation_narrative=narrative,
            ),
        ))

    return StandardResponse(status="success", data=clusters)


@router.get("", response_model=StandardResponse[list[LossReportOut]])
async def get_loss_reports(
    _current_user: User = Depends(require_role("official", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """GET /api/reports -- Official inbox, by review priority then oldest submission first."""
    result = await db.execute(
        select(LossReport)
        .where(LossReport.status != DRAFT_STATUS)
        .options(
            selectinload(LossReport.farmer),
            selectinload(LossReport.farm),
            selectinload(LossReport.crop),
            selectinload(LossReport.evidence),
            selectinload(LossReport.ai_assessments),
            selectinload(LossReport.anomaly_flags),
            selectinload(LossReport.case_history),
        )
    )
    reports = sorted(result.scalars().all(), key=inbox_key)

    data = [
        _build_report_out(r, r.farmer, r.farm, r.crop)
        for r in reports
    ]
    return StandardResponse(status="success", data=data)


@router.get("/me", response_model=StandardResponse[list[LossReportOut]])
async def get_my_reports(
    current_user: User = Depends(require_role("farmer")),
    db: AsyncSession = Depends(get_db),
):
    """GET /api/reports/me -- Farmer inbox, ordered newest first."""
    result = await db.execute(
        select(LossReport)
        .where(LossReport.farmer_id == current_user.id)
        .options(
            selectinload(LossReport.farmer),
            selectinload(LossReport.farm),
            selectinload(LossReport.crop),
            selectinload(LossReport.evidence),
            selectinload(LossReport.ai_assessments),
            selectinload(LossReport.anomaly_flags),
            selectinload(LossReport.case_history),
        )
        .order_by(LossReport.created_at.desc())
    )
    reports = result.scalars().all()

    data = [
        _build_report_out(r, r.farmer, r.farm, r.crop)
        for r in reports
    ]
    return StandardResponse(status="success", data=data)


@router.post("/submit", response_model=StandardResponse[ReportSubmitResponse], status_code=201)
async def submit_loss_report(
    crop_type: str = Form(..., max_length=50),
    draft_id: uuid.UUID | None = Form(None),
    incident_type: str = Form(...),
    village: str = Form(..., max_length=100),
    district: str = Form(..., max_length=100),
    state: str = Form(..., max_length=100),
    lat: float = Form(..., ge=-90, le=90),
    lng: float = Form(..., ge=-180, le=180),
    submission_id: str | None = Form(None, min_length=1, max_length=100),
    incident_time: str = Form(...),   # ISO-8601 string
    description: str = Form("", max_length=1000),
    file: UploadFile = File(...),
    drone_image: UploadFile | None = File(None),  # Phase 9 -- optional multispectral/drone capture
    current_user: User = Depends(require_role("farmer")),
    db: AsyncSession = Depends(get_db),
):
    """POST /api/reports/submit -- Farmer submits a new loss report with evidence image."""
    # -- Validate declared content-type (cheap first check, client-controlled --
    # NOT trusted alone, see magic-byte check below) -----------------------
    if file.content_type not in {"image/jpeg", "image/jpg", "image/png", "image/webp"}:
        raise HTTPException(
            status_code=422,
            detail="Evidence file must be JPEG, PNG, or WebP.",
        )

    # -- Validate incident_type against canonical whitelist -----------------
    if incident_type not in VALID_INCIDENT_TYPES:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Invalid incident_type '{incident_type}'. "
                f"Must be one of: {sorted(VALID_INCIDENT_TYPES)}"
            ),
        )

    # -- Validate drone_image content-type up front, if provided ------------
    if drone_image is not None and drone_image.content_type not in VALID_DRONE_CONTENT_TYPES:
        raise HTTPException(
            status_code=422,
            detail="Drone image must be JPEG, PNG, WebP, or TIFF.",
        )

    # Serialize farm creation and retries only for this account.
    await db.execute(select(User.id).where(User.id == current_user.id).with_for_update())
    if submission_id:
        existing = await db.scalar(select(LossReport).where(
            LossReport.farmer_id == current_user.id, LossReport.submission_id == submission_id
        ).options(selectinload(LossReport.anomaly_flags)))
        if existing:
            if draft_id and existing.id != draft_id:
                raise HTTPException(409, "Submission already belongs to another claim.")
            checks = report_checks(existing)
            return StandardResponse(status="success", data=ReportSubmitResponse(
                id=existing.id, confidence_score=existing.confidence_score if checks is None else None,
                status=existing.status, priority=review_priority(existing, checks),
                evidence_checks=checks, historical=checks is None,
                manual_check_needed=checks.manual_check_needed if checks else False,
            ))

    # -- Resolve or create Farm for this farmer ------------------------------
    draft = None
    if draft_id:
        draft = await db.scalar(select(LossReport).where(
            LossReport.id == draft_id, LossReport.farmer_id == current_user.id
        ).with_for_update())
        if draft is None:
            raise HTTPException(404, "Draft not found.")
        if draft.status != DRAFT_STATUS:
            raise HTTPException(409, "Draft has already been confirmed.")

    farm_query = select(Farm).where(Farm.farmer_id == current_user.id)
    if draft:
        farm_query = farm_query.where(Farm.id == draft.farm_id)
    else:
        farm_query = farm_query.where(Farm.village == village, Farm.district == district)
    farm = (await db.execute(farm_query)).scalar_one_or_none()
    if draft and (not farm or (farm.village, farm.district, farm.state) != (village, district, state)):
        raise HTTPException(409, "The draft must use its original farm.")
    if farm is None:
        farm = Farm(
            farmer_id=current_user.id,
            farm_name=f"{village} Farm",
            area_acres=None,
            village=village,
            district=district,
            state=state,
            location=from_shape(Point(lng, lat), srid=4326),
        )
        db.add(farm)
        await db.flush()

    # -- Resolve or create Crop ------------------------------------------------
    crop_result = await db.execute(
        select(Crop).where(Crop.farm_id == farm.id, Crop.crop_type == crop_type)
    )
    crop = crop_result.scalar_one_or_none()
    if crop is None:
        crop = Crop(farm_id=farm.id, crop_type=crop_type)
        db.add(crop)
        await db.flush()

    # -- Parse incident_time ----------------------------------------------------
    try:
        parsed_time = local_time(datetime.fromisoformat(incident_time))
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="incident_time must be a valid ISO-8601 datetime string.",
        )

    # -- Create LossReport record -----------------------------------------------
    loss_report = draft or LossReport(
        farmer_id=current_user.id, farm_id=farm.id,
    )
    if draft:
        db.add(CaseHistory(loss_report_id=draft.id, old_status=DRAFT_STATUS,
                           new_status="submitted", changed_by=current_user.id,
                           remarks="Farmer confirmed the weather draft with evidence."))
    loss_report.submission_id = submission_id
    loss_report.crop_id = crop.id
    loss_report.incident_type = incident_type
    loss_report.incident_time = parsed_time
    loss_report.description = description
    loss_report.location = from_shape(Point(lng, lat), srid=4326)
    loss_report.status = "submitted"
    db.add(loss_report)
    await db.flush()   # get loss_report.id before commit

    # -- Upload ground evidence image to MinIO -----------------------------------
    # 5.4.3: read in bounded chunks so an oversized upload can't be fully
    # loaded into memory before we notice -- abort as soon as the cap is hit.
    max_size = settings.max_upload_size_bytes
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)  # 1 MB at a time
        if not chunk:
            break
        total += len(chunk)
        if total > max_size:
            raise HTTPException(
                status_code=413,
                detail=f"Evidence file exceeds the {max_size // (1024 * 1024)} MB limit.",
            )
        chunks.append(chunk)
    image_bytes = b"".join(chunks)

    if not image_bytes:
        raise HTTPException(
            status_code=422,
            detail="Evidence file is empty.",
        )

    # 5.4.3: the declared content-type header is client-supplied and trivially
    # spoofable -- actually decode the bytes to confirm this is a real image,
    # not just something labelled image/jpeg.
    try:
        probe = Image.open(io.BytesIO(image_bytes))
        if probe.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("Unsupported photo format")
        probe.verify()
        with Image.open(io.BytesIO(image_bytes)) as decoded:
            decoded.load()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(
            status_code=422,
            detail="Evidence file is not a valid image.",
        )

    # -- Phase H: EXIF Geotag Verification ------------------------------------
    # H.1: extract GPS EXIF; H.2: compare to farm location; H.3: flag result.
    # Done before the upload so we don't store and then immediately discard
    # the bytes; image_bytes is still in-memory at this point.
    exif_result = check_exif_geotag(
        image_bytes=image_bytes,
        farm_lat=lat,
        farm_lng=lng,
        tolerance_km=settings.exif_geotag_tolerance_km,
    )
    log.info(
        "EXIF geotag check for report %s: status=%s distance_km=%s",
        loss_report.id,
        exif_result.status,
        exif_result.distance_km,
    )

    # Map each outcome to an AnomalyFlag (MATCH needs no flag).
    if exif_result.status == ExifGeoStatus.MISMATCH:
        db.add(AnomalyFlag(
            loss_report_id=loss_report.id,
            flag_type="location_mismatch",
            severity="critical",
            reason=exif_result.detail,
            score=float(exif_result.distance_km) if exif_result.distance_km is not None else None,
        ))
    elif exif_result.status == ExifGeoStatus.NO_GPS:
        db.add(AnomalyFlag(
            loss_report_id=loss_report.id,
            flag_type="unverified_location",
            severity="warning",
            reason=exif_result.detail,
            score=None,
        ))
    elif exif_result.status == ExifGeoStatus.PARSE_ERR:
        # Corrupt EXIF — treat as unverified, but note the parse problem.
        db.add(AnomalyFlag(
            loss_report_id=loss_report.id,
            flag_type="unverified_location",
            severity="info",
            reason=exif_result.detail,
            score=None,
        ))
    # ExifGeoStatus.MATCH: GPS verified — no flag required.

    object_name = f"evidence/{loss_report.id}/{uuid.uuid4().hex}.jpg"

    # -- Upload optional drone/multispectral image to MinIO (Phase 9) -----------
    # Same bounded-read + magic-byte pattern as the ground photo above. Kept
    # entirely best-effort: any failure here should not block a valid claim
    # submission, so validation failures raise, but the image itself is
    # optional and its absence changes nothing downstream (ai_pipeline.py
    # treats a missing drone image as ndvi_score=None).
    drone_object_name: str | None = None
    if drone_image is not None:
        drone_chunks: list[bytes] = []
        drone_total = 0
        while True:
            chunk = await drone_image.read(1024 * 1024)
            if not chunk:
                break
            drone_total += len(chunk)
            if drone_total > max_size:
                raise HTTPException(
                    status_code=413,
                    detail=f"Drone image exceeds the {max_size // (1024 * 1024)} MB limit.",
                )
            drone_chunks.append(chunk)
        drone_bytes = b"".join(drone_chunks)

        if drone_bytes:
            try:
                drone_probe = Image.open(io.BytesIO(drone_bytes))
                drone_probe.verify()
            except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
                raise HTTPException(
                    status_code=422,
                    detail="Drone image is not a valid image.",
                )
            drone_ext = (drone_image.content_type or "image/jpeg").split("/")[-1]
            drone_object_name = f"evidence/{loss_report.id}/drone-{uuid.uuid4().hex}.{drone_ext}"
            upload_bytes(
                drone_object_name,
                drone_bytes,
                content_type=drone_image.content_type or "image/jpeg",
            )

    upload_bytes(object_name, image_bytes, content_type=Image.MIME[probe.format])
    # The worker republishes this payload until evidence and checks commit together.
    pending = EvidenceChecks()
    # A confirmed draft starts its first farmer-submitted assessment here.
    loss_report.evidence_checks = pending.model_dump()
    # Legacy drafts can carry a non-null placeholder. Preserve their database values.
    pending_priority = pending.priority(exif_result.status == ExifGeoStatus.MISMATCH)
    if loss_report.confidence_score is None:
        loss_report.priority = pending_priority
    loss_report.pending_evidence = {
        "object_name": object_name, "lat": lat, "lon": lng, "drone_object_name": drone_object_name,
    }
    loss_report.next_dispatch = datetime.now(UTC)
    await db.commit()

    return StandardResponse(
        status="success",
        message="Loss report submitted. Evidence checks are queued.",
        data=ReportSubmitResponse(
            id=loss_report.id,
            confidence_score=None, evidence_checks=pending, manual_check_needed=True,
            status="submitted",
            priority=pending_priority,
        ),
    )


@router.patch("/{report_id}/status", response_model=StandardResponse[dict])
async def update_report_status(
    report_id: uuid.UUID,
    new_status: str = Form(..., alias="status"),
    remarks: str | None = Form(None, max_length=1000),
    current_user: User = Depends(require_role("official", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """PATCH /api/reports/{report_id}/status -- Official updates claim status with audit log."""
    if new_status not in VALID_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status. Must be one of: {VALID_STATUSES}",
        )

    report = await db.get(LossReport, report_id, with_for_update=True)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

    if report.status == DRAFT_STATUS:
        raise HTTPException(status_code=409, detail="Awaiting farmer confirmation.")
    if report.pending_evidence:
        raise HTTPException(status_code=409, detail="Evidence checks are still pending.")
    if new_status not in TRANSITIONS.get(report.status, ()):
        raise HTTPException(409, "That decision is not permitted from the current status.")
    if new_status in {"rejected", "more_info_required"} and not (remarks or "").strip():
        raise HTTPException(status_code=422, detail="Explain the decision to the farmer.")
    old_status = report.status
    report.status = new_status

    # Append immutable audit record
    history = CaseHistory(
        loss_report_id=report.id,
        old_status=old_status,
        new_status=new_status,
        changed_by=current_user.id,
        remarks=remarks,
    )
    db.add(history)
    await db.commit()

    return StandardResponse(
        status="success",
        data={
            "id": str(report.id),
            "status": new_status,
            "remarks": remarks,
        },
    )


@router.get("/{report_id}/certificate")
async def get_report_certificate(
    report_id: uuid.UUID,
    current_user: User = Depends(require_role("farmer", "official", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """
    GET /api/reports/{report_id}/certificate -- Phase 7.2.
    Generates a PMFBY-handoff PDF certificate for an approved claim.
    Farmers may only fetch their own reports; officials/admins can fetch any.
    """
    result = await db.execute(
        select(LossReport)
        .where(LossReport.id == report_id)
        .options(
            selectinload(LossReport.farmer),
            selectinload(LossReport.farm).selectinload(Farm.village_contact),
            selectinload(LossReport.crop),
            selectinload(LossReport.ai_assessments),
            selectinload(LossReport.anomaly_flags),
        )
    )
    report = result.scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

    if current_user.role == "farmer" and report.farmer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only access certificates for your own reports.",
        )

    if report.status not in CERTIFICATE_ELIGIBLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Certificate not available -- claim status is '{report.status}'. "
                f"Must be one of {CERTIFICATE_ELIGIBLE_STATUSES} to issue a certificate."
            ),
        )

    pdf_bytes = generate_certificate_pdf(
        report=report,
        farmer=report.farmer,
        farm=report.farm,
        crop=report.crop,
        village_contact=report.farm.village_contact,
    )

    filename = f"fasalrakshak-certificate-{report.id.hex[:12]}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export")
async def export_reports(
    format: str = Query("xlsx", pattern="^(xlsx|csv)$"),
    pmfby_ready_only: bool = Query(
        True, description="If true (default), only 'verified' claims are included."
    ),
    status_filter: str | None = Query(
        None, alias="status",
        description="Comma-separated statuses to include, overrides pmfby_ready_only if set.",
    ),
    from_date: str | None = Query(None, description="ISO date, filters incident_time >= this date."),
    to_date: str | None = Query(None, description="ISO date, filters incident_time <= this date."),
    current_user: User = Depends(require_role("official", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """
    GET /api/reports/export -- Phase 7.3. Batch CSV/XLSX export for PMFBY handoff.
    Defaults to only PMFBY-ready claims (verified); pass
    ?status=a,b,c to override, or ?pmfby_ready_only=false for everything.
    """
    query = select(LossReport).where(LossReport.status != DRAFT_STATUS).options(
        selectinload(LossReport.farmer),
        selectinload(LossReport.farm),
        selectinload(LossReport.crop),
        selectinload(LossReport.anomaly_flags),
    )

    if status_filter:
        statuses = {s.strip() for s in status_filter.split(",") if s.strip()}
        query = query.where(LossReport.status.in_(statuses))
    elif pmfby_ready_only:
        query = query.where(LossReport.status.in_(CERTIFICATE_ELIGIBLE_STATUSES))

    try:
        lower, upper, exclusive = date_filters(from_date, to_date)
    except (ValueError, OverflowError):
        raise HTTPException(422, "Use a valid ascending ISO date range (IST).")
    if lower:
        query = query.where(LossReport.incident_time >= lower)
    if upper:
        query = query.where(
            LossReport.incident_time < upper if exclusive else LossReport.incident_time <= upper
        )

    query = query.order_by(LossReport.incident_time.desc())
    result = await db.execute(query)
    reports = list(result.scalars().all())

    timestamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")

    if format == "csv":
        content = generate_csv_export(reports)
        media_type = "text/csv"
        filename = f"fasalrakshak-export-{timestamp}.csv"
    else:
        content = generate_xlsx_export(reports)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = f"fasalrakshak-export-{timestamp}.xlsx"

    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/batch-export", response_model=StandardResponse[BatchExportResponse])
async def export_verified_batch(
    body: BatchExportRequest,
    admin: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    from app.services.pmfby_export_service import compile_pmfby_batch

    if body.date_range.end < body.date_range.start:
        raise HTTPException(status_code=422, detail="End date must follow the start date.")
    batch = await compile_pmfby_batch(
        db, state=body.state, district=body.district, date_range=body.date_range, exported_by=admin,
    )
    return StandardResponse(status="success", data=batch)
