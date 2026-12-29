"""Preserve GPS mismatch distances up to half the circumference of Earth."""
from alembic import op
import sqlalchemy as sa

revision = "004_exif_distance"
down_revision = "003_optional_area"


def upgrade():
    op.alter_column("anomaly_flags", "score", type_=sa.Numeric(9, 3))


def downgrade():
    op.alter_column("anomaly_flags", "score", type_=sa.Numeric(5, 2))
