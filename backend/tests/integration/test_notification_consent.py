"""Database policy checks only. No external calls or deliverable numbers."""
import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.models.village_contact import VillageContact
from app.models.pradhan_notification import PradhanNotification
from app.services.notification_dispatch_service import (
    MAX_ATTEMPTS, _pending, accepts_alerts, dispatch_pending_notifications,
)


async def test_notification_policy(db_session):
    assert settings.app_env == "test" and not settings.notification_dispatch_enabled
    db = db_session
    # Reserved fictional UK drama number, never dispatched.
    contact = VillageContact(village=uuid.uuid4().hex, district="Test", state="Test",
                             pradhan_name="Test", pradhan_phone="+447700900000")
    db.add(contact)
    await db.flush()
    assert not accepts_alerts(contact)
    contact.sms_opt_in = True
    assert accepts_alerts(contact)
    args = dict(batch_id=uuid.uuid4(), village_contact_id=contact.id, claim_count=1, message="Test")
    item = PradhanNotification(**args)
    db.add(item)
    await db.flush()
    query = _pending().where(PradhanNotification.id == item.id)
    assert await db.scalar(query) is item
    assert await dispatch_pending_notifications(db) == 0 and item.attempts == 0
    item.attempts = MAX_ATTEMPTS
    await db.flush()
    assert await db.scalar(query) is None
    item.attempts = 1
    item.dispatch_error = "Unconfirmed delivery"
    await db.flush()
    assert await db.scalar(query) is None
    with pytest.raises(IntegrityError):
        async with db.begin_nested():
            db.add(PradhanNotification(**args))
            await db.flush()
    await db.rollback()
