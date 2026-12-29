"""
Phase 7.3 - PMFBY handoff batch compilation.

This service compiles verified crop-loss claims into a structured data export
for PMFBY office handoff. It deliberately performs no payment, disbursement, or
claim settlement action.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.case_history import CaseHistory
from app.models.farm import Farm
from app.models.loss_report import LossReport
from app.models.user import User
from app.schemas.report import (
    BatchExportClaim,
    BatchExportDateRange,
    BatchExportPradhanContact,
    BatchExportResponse,
)

PMFBY_EXPORT_REMARK_PREFIX = "PMFBY batch export"
PMFBY_ELIGIBLE_STATUSES = {"verified"}


def _already_exported(report: LossReport) -> bool:
    return any(
        history.remarks is not None
        and history.remarks.startswith(PMFBY_EXPORT_REMARK_PREFIX)
        for history in report.case_history
    )


def _latest_weather_correlation(report: LossReport) -> float | None:
    if not report.weather_events:
        return None
    latest = max((w for w in report.weather_events if w.anomaly_score is not None),
                 key=lambda w: w.created_at, default=None)
    anomaly_score = latest.anomaly_score if latest else None
    return float(anomaly_score) if anomaly_score is not None else None


def _evidence_reference(report: LossReport) -> str | None:
    if not report.evidence:
        return None
    return report.evidence[0].file_url


def _pradhan_contact(farm: Farm) -> BatchExportPradhanContact | None:
    if farm.village_contact is None:
        return None
    return BatchExportPradhanContact(
        name=farm.village_contact.pradhan_name,
        phone=farm.village_contact.pradhan_phone,
    )


async def compile_pmfby_batch(
    db: AsyncSession,
    *,
    state: str,
    district: str,
    date_range: BatchExportDateRange,
    exported_by: User,
) -> BatchExportResponse:
    """
    Builds a PMFBY handoff dataset for newly verified claims in one district.

    "Newly verified" means the report is currently verified/auto-approved and
    has not already been included in a PMFBY batch export audit entry.
    """
    if date_range.end < date_range.start:
        raise ValueError("date_range.end must be on or after date_range.start.")

    batch_id = uuid.uuid4()
    start_dt = datetime.combine(date_range.start, time.min, tzinfo=UTC)
    end_dt = datetime.combine(date_range.end, time.max, tzinfo=UTC)

    result = await db.execute(
        select(LossReport)
        .join(LossReport.farm)
        .where(
            LossReport.status.in_(PMFBY_ELIGIBLE_STATUSES),
            Farm.state == state,
            Farm.district == district,
            LossReport.incident_time >= start_dt,
            LossReport.incident_time <= end_dt,
        )
        .options(
            selectinload(LossReport.farmer),
            selectinload(LossReport.farm).selectinload(Farm.village_contact),
            selectinload(LossReport.crop),
            selectinload(LossReport.evidence),
            selectinload(LossReport.ai_assessments),
            selectinload(LossReport.weather_events),
            selectinload(LossReport.case_history),
        )
        .order_by(LossReport.incident_time.asc(), LossReport.created_at.asc())
        .with_for_update(of=LossReport)
    )
    reports = [report for report in result.scalars().all() if not _already_exported(report)]

    claims = [
        BatchExportClaim(
            claim_id=report.id,
            farmer_name=report.farmer.name,
            farmer_phone=report.farmer.phone,
            village=report.farm.village,
            district=report.farm.district,
            state=report.farm.state,
            crop_type=report.crop.crop_type,
            incident_type=report.incident_type,
            incident_time=report.incident_time,
            status=report.status,
            confidence_score=float(report.confidence_score),
            rgb_vari=report.rgb_vari,
            damage_percentage=None,
            weather_correlation=_latest_weather_correlation(report),
            evidence_reference=_evidence_reference(report),
            pradhan_contact=_pradhan_contact(report.farm),
        )
        for report in reports
    ]

    from app.models.pradhan_notification import PradhanNotification
    from app.services.notification_dispatch_service import accepts_alerts
    from collections import defaultdict

    village_claims_count = defaultdict(int)

    for report in reports:
        if accepts_alerts(report.farm.village_contact):
            village_claims_count[report.farm.village_contact_id] += 1

        db.add(
            CaseHistory(
                loss_report_id=report.id,
                old_status=report.status,
                new_status=report.status,
                changed_by=exported_by.id,
                remarks=(
                    f"{PMFBY_EXPORT_REMARK_PREFIX} {batch_id}: claim included in "
                    "data handoff dataset. No payment or disbursement action taken."
                ),
            )
        )

    for v_id, count in village_claims_count.items():
        db.add(
            PradhanNotification(
                village_contact_id=v_id,
                batch_id=batch_id,
                claim_count=count,
                message=f"A batch containing {count} verified claim(s) from your village has been processed for PMFBY handoff."
            )
        )

    await db.commit()

    return BatchExportResponse(
        batch_id=batch_id,
        state=state,
        district=district,
        date_range=date_range,
        claim_count=len(claims),
        dataset_url=None,
        claims=claims,
    )
