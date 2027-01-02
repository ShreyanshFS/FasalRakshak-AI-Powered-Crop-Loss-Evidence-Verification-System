"""
Loss Report endpoints — exactly per API_SPECIFICATION.md + ERROR_HANDLING.md.

GET  /api/reports                     — Official inbox (official | admin)
GET  /api/reports/geo-summary         — GIS cluster summary for the map (official | admin)
POST /api/reports/submit              — Farmer submits a new loss report (farmer)
PATCH /api/reports/{report_id}/status — Official updates claim status (official | admin)
"""
from __future__ import annotations

import io
import logging
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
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
from app.models.evidence import Evidence
from app.models.farm import Farm
from app.models.loss_report import LossReport
from app.models.user import User
from app.schemas.common import StandardResponse
from app.schemas.geo import GeoCluster, WeatherSummary
from app.schemas.report import (
    AIAssessmentOut,
    AnomalyFlagOut,
    BatchExportRequest,
    BatchExportResponse,
    LocationOut,
    LossReportOut,
    ReportSubmitResponse,
)
from app.services.certificate_service import generate_certificate_pdf
from app.services.draft_claim_service import DRAFT_STATUS
from app.services.pmfby_export_service import compile_pmfby_batch
from app.services.storage_service import (
    generate_presigned_get_url,
    object_name_from_url,
    object_url,
    upload_bytes,
)
from app.workers.consumer import publish_ai_event

router = APIRouter(prefix="/reports", tags=["Loss Reports"])
log = logging.getLogger(__name__)

VALID_STATUSES = {"verified", "rejected", "more_info_required", "under_review"}

# Phase 7.2 — a certificate can only be issued once a claim is actually approved,
# Keep certificates available for previously auto-approved historical claims.
CERTIFICATE_ELIGIBLE_STATUSES = {"verified", "auto_approved"}

# Canonical incident types — must match the farmer dropdown and GIS map legend exactly.
# CV model coverage: Flood/Pest are partially covered; Drought/Hail/Fire/Frost/Cyclone/Landslide
# are not explicitly modelled — the CV pipeline runs on pixels only and ignores incident_type.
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



def _build_report_out(report: LossReport, farmer: User, farm: Farm, crop: Crop) -> LossReportOut:
    """
    Assembles the LossReportOut response shape defined in API_SPECIFICATION.md,
    including the embedded ai_assessment block if assessments exist.
    """
    from geoalchemy2.shape import to_shape
    point = to_shape(report.location)

    flags_out = [
        AnomalyFlagOut(
            flag_type=f.flag_type,
            severity=f.severity,
            reason=f.reason,
            score=float(f.score) if f.score is not None else None,
        )
        for f in report.anomaly_flags
    ]

    # Latest AI assessment
    ai_out = None
    if report.ai_assessments:
        latest_ai = report.ai_assessments[-1]
        latest_weather = report.weather_events[-1] if report.weather_events else None
        # Reconstruct blur_score from quality_score inverse (stored on evidence)
        blur_score = 0.0
        quality_score = 0.0
        if report.evidence:
            ev = report.evidence[0]
            quality_score = float(ev.quality_score or 0.0)
            # Reverse of normalise_blur_to_quality: blur = (quality/100)*300
            blur_score = (quality_score / 100.0) * 300.0

        ai_out = AIAssessmentOut(
            crop_detected=latest_ai.crop_prediction if latest_ai.damage_assessed else None,
            damage_type=latest_ai.damage_type if latest_ai.damage_assessed else None,
            damage_percentage=(
                float(latest_ai.damage_percentage) if latest_ai.damage_assessed else None
            ),
            quality_score=quality_score,
            blur_score=round(blur_score, 2),
            weather_correlation=float(latest_weather.anomaly_score) if latest_weather else 0.0,
            anomaly_flags=flags_out,
        )

    # Latest evidence image URL
    image_url = None
    if report.evidence:
        obj_name = object_name_from_url(report.evidence[0].file_url)
        try:
            image_url = generate_presigned_get_url(obj_name)
        except Exception:
            # 5.4.5: don't leak the raw internal MinIO object URL to the client —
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
        description=report.description,
        status=report.status,
        priority=report.priority,
        confidence_score=float(report.confidence_score),
        location=LocationOut(lat=point.y, lng=point.x),
        evidence_image_url=image_url,
        anomaly_flags=flags_out,
        ai_assessment=ai_out,
    )


@router.get("/geo-summary", response_model=StandardResponse[list[GeoCluster]])
async def get_geo_summary(
    _current_user: User = Depends(require_role("official", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """
    GET /api/reports/geo-summary — Aggregated GIS cluster data for the map view.

    Groups loss_reports by (farm.district, farm.village), computes:
      - PostGIS centroid of all report locations in the cluster
      - Dominant incident_type (mode)
      - Average AI confidence score
      - Average rainfall_mm, anomaly_score from weather_events
    Returns real weather data — never placeholders.
    """
    # Phase 6 Task 3: :draft_status excludes weather-triggered drafts
    # (pending_farmer_confirmation) from every subquery here — unconfirmed
    # drafts shouldn't appear as clusters on the official map either.
    sql = text("""
        WITH cluster_base AS (
            SELECT
                f.district,
                f.village,
                COUNT(lr.id)                                          AS report_count,
                AVG(lr.confidence_score)                              AS avg_confidence,
                ST_Y(ST_AsText(ST_Centroid(ST_Collect(lr.location)))::geometry) AS centroid_lat,
                ST_X(ST_AsText(ST_Centroid(ST_Collect(lr.location)))::geometry) AS centroid_lng,
                AVG(we.rainfall_mm)                                   AS avg_rainfall,
                AVG(we.max_temperature)                               AS avg_temperature,
                AVG(we.wind_speed_kmh)                                AS avg_wind,
                AVG(we.anomaly_score)                                 AS avg_anomaly,
                -- Pick the most recent event_type as representative
                (SELECT we2.event_type
                 FROM weather_events we2
                 JOIN loss_reports lr2 ON we2.loss_report_id = lr2.id
                 JOIN farms f2 ON lr2.farm_id = f2.id
                 WHERE f2.district = f.district AND f2.village = f.village
                   AND lr2.status != :draft_status
                 ORDER BY we2.id DESC LIMIT 1
                ) AS event_type,
                -- Dominant incident_type by count
                (SELECT lr3.incident_type
                 FROM loss_reports lr3
                 JOIN farms f3 ON lr3.farm_id = f3.id
                 WHERE f3.district = f.district AND f3.village = f.village
                   AND lr3.status != :draft_status
                 GROUP BY lr3.incident_type
                 ORDER BY COUNT(*) DESC LIMIT 1
                ) AS dominant_incident_type
            FROM loss_reports lr
            JOIN farms f ON lr.farm_id = f.id
            LEFT JOIN weather_events we ON we.loss_report_id = lr.id
            WHERE lr.status != :draft_status
            GROUP BY f.district, f.village
        )
        SELECT *
        FROM cluster_base
        ORDER BY report_count DESC
    """)

    result = await db.execute(sql, {"draft_status": DRAFT_STATUS})
    rows = result.mappings().all()

    clusters: list[GeoCluster] = []
    for row in rows:
        rainfall = float(row["avg_rainfall"]) if row["avg_rainfall"] is not None else None
        anomaly  = float(row["avg_anomaly"])  if row["avg_anomaly"]  is not None else None

        # Build human-readable weather causality narrative from real data
        if rainfall is not None and anomaly is not None:
            if anomaly >= 70 and rainfall >= 50:
                narrative = (
                    f"Matches heavy rainfall event: {rainfall:.1f}mm recorded — "
                    "strong weather causality confirmed."
                )
            elif anomaly >= 40:
                narrative = (
                    f"Moderate weather anomaly detected ({anomaly:.0f}% correlation) — "
                    "possible causality. Manual cross-check recommended."
                )
            else:
                narrative = (
                    f"No significant weather anomaly found (score: {anomaly:.0f}%) — "
                    "flag for manual field inspection."
                )
        else:
            narrative = "Weather data pending AI processing for this cluster."

        clusters.append(GeoCluster(
            cluster_id=f"{row['district']}::{row['village']}",
            district=row["district"],
            village=row["village"],
            lat=float(row["centroid_lat"]),
            lng=float(row["centroid_lng"]),
            report_count=int(row["report_count"]),
            dominant_incident_type=row["dominant_incident_type"] or "Unknown",
            avg_confidence_score=round(float(row["avg_confidence"]), 1),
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
    """
    GET /api/reports — Official inbox, ordered newest first.

    Phase 6 Task 3: weather-triggered drafts (status=pending_farmer_confirmation)
    are excluded here — they haven't been confirmed by the farmer with GPS +
    photo evidence yet, so they're not real submissions for officials to review.
    They remain visible to the farmer via GET /api/reports/me.
    """
    result = await db.execute(
        select(LossReport)
        .where(LossReport.status != DRAFT_STATUS)
        .options(
            selectinload(LossReport.farmer),
            selectinload(LossReport.farm),
            selectinload(LossReport.crop),
            selectinload(LossReport.evidence),
            selectinload(LossReport.ai_assessments),
            selectinload(LossReport.weather_events),
            selectinload(LossReport.anomaly_flags),
        )
        .order_by(LossReport.created_at.desc())
    )
    reports = result.scalars().all()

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
    """GET /api/reports/me — Farmer inbox, ordered newest first."""
    result = await db.execute(
        select(LossReport)
        .where(LossReport.farmer_id == current_user.id)
        .options(
            selectinload(LossReport.farmer),
            selectinload(LossReport.farm),
            selectinload(LossReport.crop),
            selectinload(LossReport.evidence),
            selectinload(LossReport.ai_assessments),
            selectinload(LossReport.weather_events),
            selectinload(LossReport.anomaly_flags),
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
    crop_type: str = Form(..., max_length=100),
    incident_type: str = Form(...),
    village: str = Form(..., max_length=100),
    district: str = Form(..., max_length=100),
    state: str = Form(..., max_length=100),
    lat: float = Form(...),
    lng: float = Form(...),
    incident_time: str = Form(...),   # ISO-8601 string
    description: str = Form("", max_length=1000),
    draft_id: uuid.UUID | None = Form(None),
    report_id: uuid.UUID | None = Form(None),
    file: UploadFile = File(...),
    current_user: User = Depends(require_role("farmer")),
    db: AsyncSession = Depends(get_db),
):
    """
    POST /api/reports/submit — Farmer submits a new loss report with evidence image.

    Phase 6 Task 4: if draft_id is provided, this confirms an existing
    weather-triggered draft (status=pending_farmer_confirmation) instead of
    creating a brand-new LossReport — the draft row's id, farm_id, and crop_id
    are preserved; the farmer's real GPS + photo evidence overwrite the
    pre-filled placeholder values.

    report_id is an optional id chosen by the client for a new claim. If the
    connection drops before the reply arrives, the client can send the same claim
    again and gets the saved one back, not a second claim with a "reused" photo.
    """
    if report_id is not None and draft_id is None:
        sent_before = await db.get(LossReport, report_id)
        if sent_before is not None:
            if sent_before.farmer_id != current_user.id:
                raise HTTPException(status.HTTP_409_CONFLICT, "This claim id is already in use.")
            return StandardResponse(
                status="success",
                message="This claim was already received.",
                data=ReportSubmitResponse(
                    id=sent_before.id,
                    confidence_score=float(sent_before.confidence_score),
                    status=sent_before.status,
                    priority=sent_before.priority,
                ),
            )

    existing_draft: LossReport | None = None
    if draft_id is not None:
        draft_result = await db.execute(
            select(LossReport).where(
                LossReport.id == draft_id,
                LossReport.farmer_id == current_user.id,
                LossReport.status == DRAFT_STATUS,
            )
        )
        existing_draft = draft_result.scalar_one_or_none()
        if existing_draft is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Pending draft not found, already confirmed, or not yours.",
            )

    # ── Validate declared content-type (cheap first check, client-controlled —
    # NOT trusted alone, see magic-byte check below) ─────────────────────────
    if file.content_type not in {"image/jpeg", "image/jpg", "image/png", "image/webp"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Evidence file must be JPEG, PNG, or WebP.",
        )

    # ── Validate incident_type against canonical whitelist ───────────────────
    if incident_type not in VALID_INCIDENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Invalid incident_type '{incident_type}'. "
                f"Must be one of: {sorted(VALID_INCIDENT_TYPES)}"
            ),
        )

    # ── Resolve or create Farm for this farmer ───────────────────────────────
    farm_result = await db.execute(
        select(Farm).where(
            Farm.farmer_id == current_user.id,
            Farm.village == village,
            Farm.district == district,
        )
    )
    farm = farm_result.scalar_one_or_none()
    if farm is None:
        farm = Farm(
            farmer_id=current_user.id,
            farm_name=f"{village} Farm",
            area_acres=1.0,
            village=village,
            district=district,
            state=state,
            location=from_shape(Point(lng, lat), srid=4326),
        )
        db.add(farm)
        await db.flush()

    # ── Resolve or create Crop ───────────────────────────────────────────────
    crop_result = await db.execute(
        select(Crop).where(Crop.farm_id == farm.id, Crop.crop_type == crop_type)
    )
    crop = crop_result.scalar_one_or_none()
    if crop is None:
        crop = Crop(farm_id=farm.id, crop_type=crop_type)
        db.add(crop)
        await db.flush()

    # ── Parse incident_time ──────────────────────────────────────────────────
    try:
        parsed_time = datetime.fromisoformat(incident_time)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="incident_time must be a valid ISO-8601 datetime string.",
        )
    if parsed_time.tzinfo is None:
        parsed_time = parsed_time.replace(tzinfo=UTC)
    if parsed_time > datetime.now(UTC) + timedelta(hours=1):  # allow for a wrong phone clock
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The date of damage cannot be in the future.",
        )

    # ── Create or confirm LossReport record ──────────────────────────────────
    if existing_draft is not None:
        # Confirming a weather-triggered draft: keep its id (and any linked
        # WeatherEvent / notification rows tied to that id), overwrite the
        # pre-filled placeholder fields with the farmer's real submission.
        loss_report = existing_draft
        loss_report.farm_id = farm.id
        loss_report.crop_id = crop.id
        loss_report.incident_type = incident_type
        loss_report.incident_time = parsed_time
        loss_report.description = description
        loss_report.location = from_shape(Point(lng, lat), srid=4326)
        loss_report.status = "submitted"
        loss_report.priority = "medium"
        loss_report.confidence_score = 0.00
        await db.flush()
    else:
        loss_report = LossReport(
            id=report_id or uuid.uuid4(),
            farmer_id=current_user.id,
            farm_id=farm.id,
            crop_id=crop.id,
            incident_type=incident_type,
            incident_time=parsed_time,
            description=description,
            location=from_shape(Point(lng, lat), srid=4326),
            status="submitted",
            priority="medium",
            confidence_score=0.00,
        )
        db.add(loss_report)
        await db.flush()   # get loss_report.id before commit

    # ── Upload image to MinIO ────────────────────────────────────────────────
    # 5.4.3: read in bounded chunks so an oversized upload can't be fully
    # loaded into memory before we notice — abort as soon as the cap is hit.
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
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Evidence file exceeds the {max_size // (1024 * 1024)} MB limit.",
            )
        chunks.append(chunk)
    image_bytes = b"".join(chunks)

    if not image_bytes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Evidence file is empty.",
        )

    # 5.4.3: the declared content-type header is client-supplied and trivially
    # spoofable — actually decode the bytes to confirm this is a real image,
    # not just something labelled image/jpeg.
    try:
        probe = Image.open(io.BytesIO(image_bytes))
        probe.verify()
    except (UnidentifiedImageError, OSError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Evidence file is not a valid image.",
        )

    object_name = f"evidence/{loss_report.id}/{uuid.uuid4().hex}.jpg"
    upload_bytes(object_name, image_bytes, content_type=file.content_type or "image/jpeg")

    # Saved with the claim, so an official can see the photo even if the automated
    # checks fail. The AI pipeline fills in the quality and duplicate fields.
    db.add(Evidence(
        loss_report_id=loss_report.id,
        file_url=object_url(object_name),
        evidence_type="photo",
        latitude=lat,
        longitude=lng,
    ))
    await db.commit()

    # ── Publish event to Redis Stream → triggers AI pipeline ─────────────────
    try:
        await publish_ai_event(
            redis_url=settings.redis_url,
            loss_report_id=str(loss_report.id),
            object_name=object_name,
            lat=lat,
            lon=lng,
        )
    except Exception:
        # The claim is safely stored. The worker finds it and queues it again.
        log.exception("Could not queue claim %s; the worker will pick it up.", loss_report.id)

    return StandardResponse(
        status="success",
        message=(
            "Draft confirmed. AI verification is in progress."
            if existing_draft is not None
            else "Loss report submitted. AI verification is in progress."
        ),
        data=ReportSubmitResponse(
            id=loss_report.id,
            confidence_score=0.00,
            status="submitted",
            priority="medium",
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
    """PATCH /api/reports/{report_id}/status — Official updates claim status with audit log."""
    if new_status not in VALID_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status. Must be one of: {VALID_STATUSES}",
        )

    report = await db.get(LossReport, report_id, with_for_update=True)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

    if report.status == "submitted":
        raise HTTPException(409, "Wait for processing before recording an official decision.")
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


@router.post("/batch-export", response_model=StandardResponse[BatchExportResponse])
async def batch_export_pmfby_handoff(
    body: BatchExportRequest,
    current_user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    """
    POST /api/reports/batch-export - Phase 7.3.
    Compiles newly verified claims into a structured PMFBY handoff dataset.

    This is a data export only. It performs no payment, disbursement, or final
    insurance settlement action.
    """
    try:
        batch = await compile_pmfby_batch(
            db,
            state=body.state,
            district=body.district,
            date_range=body.date_range,
            exported_by=current_user,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return StandardResponse(
        status="success",
        message="PMFBY handoff batch compiled. No payment action was performed.",
        data=batch,
    )


@router.get("/{report_id}/certificate")
async def get_report_certificate(
    report_id: uuid.UUID,
    current_user: User = Depends(require_role("farmer", "official", "admin")),
    db: AsyncSession = Depends(get_db),
):
    """
    GET /api/reports/{report_id}/certificate — Phase 7.2.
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
                f"Certificate not available — claim status is '{report.status}'. "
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
