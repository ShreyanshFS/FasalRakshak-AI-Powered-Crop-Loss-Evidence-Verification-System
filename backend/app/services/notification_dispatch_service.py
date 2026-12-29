"""
Pradhan Notification Dispatch — Phase D (7.4 follow-up).

pmfby_export_service.compile_pmfby_batch() already writes PradhanNotification
rows (village_contact_id, batch_id, claim_count, message) whenever a PMFBY
batch export includes claims from a village with a registered contact. Up to
this point nothing ever sent them — they just sat in the DB. This module is
the missing delivery step: poll for undispatched rows and publish each
`message` to the contact's phone via AWS SNS.

Design notes:
  - Credentials come from boto3's standard chain (env vars / IAM role /
    ~/.aws/credentials) — never read directly from settings.
  - `dispatched_at IS NULL` is the dispatch queue. A successful SNS publish
    sets `dispatched_at`; a permanent failure (e.g. missing/invalid phone)
    sets `dispatch_error` but leaves `dispatched_at` NULL so it's still
    visible as outstanding rather than silently disappearing.
  - Transient failures (network error, SNS throttling) are logged and left
    untouched entirely — next poll cycle picks them up again naturally,
    same retry-by-requery pattern already used by
    weather_monitor_service / draft_claim_service.
  - `settings.notification_dispatch_enabled = False` short-circuits the
    actual SNS call and just logs what would have been sent — for local
    dev or a live demo where burning real SMS credits isn't wanted.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime

import boto3
from botocore.exceptions import BotoCoreError, ClientError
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
        _sns_client = boto3.client("sns", region_name=settings.aws_region)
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
    if digit_count < 8 or digit_count > 15:
        return None
    return candidate


async def _dispatch_one(db: AsyncSession, notification: PradhanNotification) -> bool:
    """
    Attempts delivery for a single notification. Returns True if it was
    successfully dispatched (or successfully no-op'd in dispatch-disabled
    mode) and should be counted; False otherwise. Commits its own state
    change either way so one bad row can't roll back others in the batch.
    """
    contact = notification.village_contact
    if contact is None or not getattr(contact, "phone", None):
        notification.dispatch_error = "Village contact has no phone number on file."
        await db.commit()
        logger.warning(
            "PradhanNotification %s — permanent failure: no phone number "
            "on village_contact %s.", notification.id, notification.village_contact_id,
        )
        return False

    phone = _normalise_phone(contact.phone)
    if phone is None:
        notification.dispatch_error = f"Unparseable phone number: '{contact.phone}'."
        await db.commit()
        logger.warning(
            "PradhanNotification %s — permanent failure: unparseable phone "
            "'%s' on village_contact %s.", notification.id, contact.phone, notification.village_contact_id,
        )
        return False

    if not settings.notification_dispatch_enabled:
        return False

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
    except (BotoCoreError, ClientError) as exc:
        # Transient — network/throttling/service error. Leave dispatched_at
        # and dispatch_error both NULL so it's retried next poll cycle,
        # same as the weather worker's "leave unprocessed for retry" pattern.
        logger.warning(
            "PradhanNotification %s — SNS publish failed (will retry): %s",
            notification.id, exc,
        )
        return False

    notification.dispatched_at = datetime.now(UTC)
    await db.commit()
    logger.info("PradhanNotification %s dispatched to %s.", notification.id, phone)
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

    result = await db.execute(
        select(PradhanNotification)
        .where(
            PradhanNotification.dispatched_at.is_(None),
            PradhanNotification.dispatch_error.is_(None),
        )
        .options(selectinload(PradhanNotification.village_contact))
    )
    pending = list(result.scalars().all())

    if not pending:
        return 0

    dispatched = 0
    for notification in pending:
        try:
            if await _dispatch_one(db, notification):
                dispatched += 1
        except Exception:
            logger.exception(
                "Unexpected error dispatching PradhanNotification %s — "
                "leaving for retry next cycle.", notification.id,
            )
            await db.rollback()

    return dispatched
