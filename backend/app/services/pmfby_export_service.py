"""
Phase 7.3 - PMFBY handoff batch compilation.

This service compiles verified crop-loss claims into a structured data export
for PMFBY office handoff. It deliberately performs no payment, disbursement, or
claim settlement action.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.case_history import CaseHistory
from app.models.farm import Farm
from app.models.loss_report import LossReport
from app.models.user import User
from app.services.report_dates import day_start, local_time
from app.services.scoring_service import report_checks
from app.schemas.report import (
    BatchExportClaim,
    BatchExportDateRange,
    BatchExportPradhanContact,
    BatchExportResponse,
)

PMFBY_EXPORT_REMARK_PREFIX = "PMFBY batch export"
PMFBY_ELIGIBLE_STATUSES = {"verified"}


def _export_id(report_id: uuid.UUID) -> uuid.UUID:
    # A stable primary key identifies the one handoff per claim, independent of prose.
    return uuid.uuid5(uuid.NAMESPACE_URL, f"fasalrakshak:pmfby:{report_id}")


def _export_note(batch_id: uuid.UUID) -> str:
    return (f"{PMFBY_EXPORT_REMARK_PREFIX} {batch_id}: claim included in "
            "data handoff dataset. No payment or disbursement action taken.")


def _already_exported(report: LossReport) -> bool:
    for event in report.case_history:
        if event.id == _export_id(report.id):
            return True
        # Before deterministic IDs, only a verified-to-verified audit entry with
        # the complete generated note and a valid batch UUID qualifies.
        if not (event.old_status == event.new_status == "verified" and event.changed_by):
            continue
        note = event.remarks or ""
        try:
            batch = uuid.UUID(note[len(PMFBY_EXPORT_REMARK_PREFIX) + 1:][:36])
        except ValueError:
            continue
        if note == _export_note(batch):
            return True
    return False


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

    "Newly verified" means the report is currently verified and
    has not already been included in a PMFBY batch export audit entry.
    """
    if date_range.end < date_range.start:
        raise ValueError("date_range.end must be on or after date_range.start.")

    batch_id = uuid.uuid4()
    start_dt = day_start(date_range.start)
    end_dt = day_start(date_range.end + timedelta(days=1)) if date_range.end < date.max else None

    result = await db.execute(
        select(LossReport)
        .join(LossReport.farm)
        .where(
            LossReport.status.in_(PMFBY_ELIGIBLE_STATUSES),
            Farm.state == state,
            Farm.district == district,
            LossReport.incident_time >= start_dt,
            LossReport.incident_time < end_dt if end_dt else True,
        )
        .options(
            selectinload(LossReport.farmer),
            selectinload(LossReport.farm).selectinload(Farm.village_contact),
            selectinload(LossReport.crop),
            selectinload(LossReport.evidence),
            selectinload(LossReport.ai_assessments),
            selectinload(LossReport.case_history),
        )
        .order_by(LossReport.incident_time.asc(), LossReport.created_at.asc())
        .with_for_update(of=LossReport)
    )
    reports = [report for report in result.scalars().all() if not _already_exported(report)]

    claims = []
    for report in reports:
        checks = report_checks(report)
        claims.append(BatchExportClaim(
            claim_id=report.id,
            farmer_name=report.farmer.name,
            farmer_phone=report.farmer.phone,
            village=report.farm.village,
            district=report.farm.district,
            state=report.farm.state,
            crop_type=report.crop.crop_type,
            incident_type=report.incident_type,
            incident_time=local_time(report.incident_time),
            status=report.status,
            confidence_score=None,
            historical=checks is None,
            evidence_checks=checks,
            manual_check_needed=checks.manual_check_needed if checks else False,
            rgb_vari=checks.vegetation if checks else report.rgb_vari,
            damage_percentage=None,
            weather_correlation=checks.weather if checks else None,
            evidence_reference=_evidence_reference(report),
            pradhan_contact=_pradhan_contact(report.farm),
        ))

    from app.models.pradhan_notification import PradhanNotification
    from app.services.notification_dispatch_service import accepts_alerts
    from collections import defaultdict

    village_claims_count = defaultdict(int)

    for report in reports:
        if accepts_alerts(report.farm.village_contact):
            village_claims_count[report.farm.village_contact_id] += 1

        db.add(
            CaseHistory(
                id=_export_id(report.id),
                loss_report_id=report.id,
                old_status=report.status,
                new_status=report.status,
                changed_by=exported_by.id,
                remarks=_export_note(batch_id),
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
