"""add drone_image_url and ndvi_score to loss_reports

Revision ID: f7a8b9c0d1e2
Revises: a1b2c3d4e5f6
Create Date: 2026-08-22

Phase E / Phase 9 — Multispectral/drone evidence support.
Adds two nullable columns to loss_reports so existing rows (and the
normal non-drone submission flow) are unaffected.
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "f7a8b9c0d1e2"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "loss_reports",
        sa.Column("drone_image_url", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "loss_reports",
        sa.Column("ndvi_score", sa.Numeric(precision=5, scale=4), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("loss_reports", "ndvi_score")
    op.drop_column("loss_reports", "drone_image_url")
