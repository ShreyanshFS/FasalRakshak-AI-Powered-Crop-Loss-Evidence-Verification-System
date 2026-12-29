"""Represent an unreported farm area explicitly without changing historical values."""
from alembic import op

revision = "003_optional_area"
down_revision = "002_submission"


def upgrade():
    op.alter_column("farms", "area_acres", nullable=True)


def downgrade():
    # If unknown measurements exist, PostgreSQL refuses this change safely.
    op.alter_column("farms", "area_acres", nullable=False)
