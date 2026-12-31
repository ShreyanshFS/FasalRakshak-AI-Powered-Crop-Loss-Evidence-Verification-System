from app.models import village_contact  # noqa: F401
from app.models import pradhan_notification  # noqa: F401

# Register relationship targets for standalone commands, including bootstrap_admin.
from app.models import (  # noqa: F401
    ai_assessment, anomaly_flag, auth_audit_log, case_history, crop, evidence,
    farm, loss_report, refresh_token, user, weather_event,
)
