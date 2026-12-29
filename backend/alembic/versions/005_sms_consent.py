"""Require explicit village contact consent and bound attempts."""
import sqlalchemy as sa
from alembic import op

revision = "005_sms_consent"
down_revision = "004_exif_distance"


def upgrade():
    op.add_column("village_contacts", sa.Column("sms_opt_in", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("pradhan_notifications", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"))
    op.create_unique_constraint("uq_batch_contact", "pradhan_notifications", ["batch_id", "village_contact_id"])


def downgrade():
    op.drop_constraint("uq_batch_contact", "pradhan_notifications", type_="unique")
    op.drop_column("pradhan_notifications", "attempts")
    op.drop_column("village_contacts", "sms_opt_in")
