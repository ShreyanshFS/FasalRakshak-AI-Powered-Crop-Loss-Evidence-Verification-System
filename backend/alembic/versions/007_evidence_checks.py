"""Preserve historical scores and record the checks run on new claims."""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "007_evidence_checks"
down_revision = "006_rgb_vari"


def upgrade():
    op.add_column("loss_reports", sa.Column("evidence_checks", JSONB(), nullable=True))
    op.alter_column("loss_reports", "confidence_score", nullable=True)


def downgrade():
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM loss_reports WHERE confidence_score IS NULL
                       OR evidence_checks IS NOT NULL) THEN
                RAISE EXCEPTION '007 downgrade refused: unscored reports or evidence checks exist';
            END IF;
        END $$;
    """)
    op.alter_column("loss_reports", "confidence_score", nullable=False)
    op.drop_column("loss_reports", "evidence_checks")
