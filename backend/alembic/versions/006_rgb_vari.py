"""Store RGB estimates separately. Legacy NDVI provenance is unknown."""
from alembic import op
import sqlalchemy as sa

revision = "006_rgb_vari"
down_revision = "005_sms_consent"


def upgrade():
    op.add_column("loss_reports", sa.Column("rgb_vari", sa.Numeric(5, 4), nullable=True))


def downgrade():
    op.drop_column("loss_reports", "rgb_vari")
