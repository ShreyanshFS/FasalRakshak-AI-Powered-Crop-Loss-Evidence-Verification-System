"""Phase H — EXIF Geotag Verification (no schema change required)

Revision ID: h1i2j3k4l5m6
Revises: f7a8b9c0d1e2
Create Date: 2026-08-26

Phase H adds EXIF GPS extraction and geotag comparison logic entirely in
application code.  No database schema changes are required because:

  - evidence.latitude / evidence.longitude  already exist (baseline schema)
    and now store the EXIF-extracted coordinates instead of the form-supplied
    ones when GPS data is present.

  - anomaly_flags (flag_type, severity, reason, score) already exist and are
    reused for the three new flag types introduced in Phase H:
      * "location_mismatch"   severity="critical"  (EXIF GPS vs farm > tolerance)
      * "unverified_location" severity="warning"   (no GPS EXIF in image)
      * "unverified_location" severity="info"      (GPS tags present but corrupt)

  - settings.exif_geotag_tolerance_km (default 5.0 km) is the only new
    configuration value, added to config.py without a DB column.

This migration exists purely for auditability in the revision chain.
"""
from alembic import op  # noqa: F401  (imported for convention; unused here)
import sqlalchemy as sa  # noqa: F401

# revision identifiers, used by Alembic.
revision = "h1i2j3k4l5m6"
down_revision = "f7a8b9c0d1e2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # No DDL changes — Phase H is a pure application-layer feature.
    pass


def downgrade() -> None:
    # No DDL to revert.
    pass
