"""Register all ORM relationships for API, migration and standalone CLI entry points."""
from . import (  # noqa: F401
    ai_assessment,
    anomaly_flag,
    auth_audit_log,  # NEW — Phase 5.5
    case_history,
    crop,
    evidence,
    farm,
    loss_report,
    refresh_token,  # NEW — Phase 5.1
    user,
    village_contact,  # NEW — Phase 7.1
    weather_event,
    pradhan_notification,  # NEW — Phase 7.4
)
