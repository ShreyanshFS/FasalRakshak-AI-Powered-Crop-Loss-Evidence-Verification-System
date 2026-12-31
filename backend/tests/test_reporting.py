import uuid
from datetime import UTC, datetime
from types import SimpleNamespace as NS

import pytest

from app.services.pmfby_export_service import _already_exported, _export_id, _export_note
from app.services.report_dates import date_filters


def test_legacy_handoff_requires_exact_note_and_verified_audit_entry():
    report = NS(id=uuid.uuid4(), case_history=[])
    event = NS(id=uuid.uuid4(), old_status="verified", new_status="verified",
               changed_by=uuid.uuid4(), remarks="PMFBY batch export awaiting review")
    report.case_history.append(event)
    assert not _already_exported(report)
    event.remarks = _export_note(uuid.uuid4())
    assert _already_exported(report)
    event.old_status = "under_review"
    assert not _already_exported(report)
    event.id = _export_id(report.id)
    event.remarks = None
    assert _already_exported(report)


def test_reporting_dates():
    start, stop, exclusive = date_filters("2026-04-01", "2026-04-01")
    assert start == datetime(2026, 3, 31, 18, 30, tzinfo=UTC)
    assert stop == datetime(2026, 4, 1, 18, 30, tzinfo=UTC)
    assert exclusive
    _, stop, exclusive = date_filters(None, "2026-04-01T07:00:00+05:30")
    assert stop == datetime(2026, 4, 1, 1, 30, tzinfo=UTC)
    assert not exclusive
    with pytest.raises(ValueError):
        date_filters("2026-04-02", "2026-04-01")
