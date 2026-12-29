"""Keep evidence work durable and deduplicate a farmer's submission retries."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "002_submission"
down_revision = "h1i2j3k4l5m6"


def upgrade():
    op.add_column("loss_reports", sa.Column("submission_id", sa.String(100)))
    op.add_column("loss_reports", sa.Column("pending_evidence", JSONB()))
    op.add_column("loss_reports", sa.Column("next_dispatch", sa.DateTime(timezone=True)))
    op.create_index("uq_farmer_submission", "loss_reports", ["farmer_id", "submission_id"], unique=True)


def downgrade():
    op.drop_index("uq_farmer_submission", table_name="loss_reports")
    for name in ("next_dispatch", "pending_evidence", "submission_id"):
        op.drop_column("loss_reports", name)
