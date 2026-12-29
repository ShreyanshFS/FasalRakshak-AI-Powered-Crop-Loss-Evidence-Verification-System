"""Consent-gated SMS. Retry only explicit throttling. Ambiguous sends require manual reconciliation."""
from __future__ import annotations

import logging
from datetime import UTC, datetime

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.models.pradhan_notification import PradhanNotification

logger = logging.getLogger(__name__)

_sns_client = None


def _get_sns_client():
    global _sns_client
    if _sns_client is None:
        _sns_client = boto3.client("sns", region_name=settings.aws_region,
                                   config=Config(retries={"total_max_attempts": 1}))
    return _sns_client


def _normalise_phone(raw_phone: str) -> str | None:
    """
    SNS requires E.164 (+<countrycode><number>, digits only after '+').
    Village contact phone numbers are entered by hand and may or may not
    already have a country code — this is a best-effort normalisation, not
    a full phone validation library. Returns None if the result still
    doesn't look plausible, so the caller can treat it as a permanent
    failure rather than let SNS reject it with a less clear error.
    """
    digits = "".join(ch for ch in raw_phone if ch.isdigit() or ch == "+")
    if digits.startswith("+"):
        candidate = digits
    else:
        candidate = f"{settings.default_country_calling_code}{digits}"

    # Rough sanity check: E.164 numbers are max 15 digits after the '+'.
    digit_count = len(candidate) - 1
    if not (8 <= digit_count <= 15 and candidate.startswith("+") and candidate[1:].isascii()
            and candidate[1:].isdigit() and candidate[1] != "0"):
        return None
    return candidate


MAX_ATTEMPTS = 3


def accepts_alerts(contact) -> bool:
    return bool(contact and contact.sms_opt_in and _normalise_phone(contact.pradhan_phone or ""))


def _pending():
    return select(PradhanNotification).where(
        PradhanNotification.dispatched_at.is_(None),
        PradhanNotification.dispatch_error.is_(None),
        PradhanNotification.attempts < MAX_ATTEMPTS,
    )


async def _dispatch_one(db: AsyncSession, notification: PradhanNotification) -> bool:
    if not settings.notification_dispatch_enabled:
        return False
    contact = notification.village_contact
    if not contact or not contact.sms_opt_in:
        notification.dispatch_error = "SMS consent missing."
        await db.commit()
        return False
    phone = _normalise_phone(contact.pradhan_phone or "")
    if phone is None:
        notification.dispatch_error = "Invalid village contact number."
        await db.commit()
        return False

    # Reserve before contacting SNS so a crash cannot automatically resend an uncertain delivery.
    notification.attempts += 1
    notification.dispatch_error = "Unconfirmed delivery. Reconcile before retry."
    await db.commit()
    try:
        client = _get_sns_client()
        attrs = {
            "AWS.SNS.SMS.SMSType": {"DataType": "String", "StringValue": "Transactional"},
        }
        if settings.sns_sms_sender_id:
            attrs["AWS.SNS.SMS.SenderID"] = {
                "DataType": "String",
                "StringValue": settings.sns_sms_sender_id,
            }
        client.publish(
            PhoneNumber=phone,
            Message=notification.message,
            MessageAttributes=attrs,
        )
    except ClientError as exc:
        code = exc.response["Error"]["Code"]
        if code in {"Throttled", "Throttling", "ThrottlingException"}:
            notification.dispatch_error = None if notification.attempts < MAX_ATTEMPTS else "Retry limit reached."
            await db.commit()
        logger.warning("Notification %s declined by SNS (%s)", notification.id, code)
        return False

    notification.dispatch_error = None
    notification.dispatched_at = datetime.now(UTC)
    await db.commit()
    logger.info("PradhanNotification %s dispatched.", notification.id)
    return True


async def dispatch_pending_notifications(db: AsyncSession) -> int:
    """
    Entry point for the dispatch worker (Phase D.3). Finds every
    PradhanNotification with dispatched_at IS NULL and dispatch_error IS
    NULL (i.e. never attempted, or only transiently failed so far),
    attempts delivery, and returns the count successfully dispatched this
    cycle.
    """
    if not settings.notification_dispatch_enabled:
        return 0

    ids = (await db.scalars(_pending().with_only_columns(PradhanNotification.id))).all()
    dispatched = 0
    for notification_id in ids:
        try:
            notification = await db.scalar(
                _pending().where(PradhanNotification.id == notification_id)
                .with_for_update(skip_locked=True)
                .options(selectinload(PradhanNotification.village_contact))
                .execution_options(populate_existing=True)
            )
            if notification is not None and await _dispatch_one(db, notification):
                dispatched += 1
        except Exception:
            logger.exception("Notification %s failed. Check delivery state.", notification_id)
            await db.rollback()
    return dispatched
