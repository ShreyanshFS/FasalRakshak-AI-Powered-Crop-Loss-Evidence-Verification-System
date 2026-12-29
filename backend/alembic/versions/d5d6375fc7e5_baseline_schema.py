"""baseline schema

Revision ID: d5d6375fc7e5
Revises:
Create Date: 2026-08-21 14:47:14.288527

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import geoalchemy2

# revision identifiers, used by Alembic.
revision: str = 'd5d6375fc7e5'
down_revision: Union[str, Sequence[str], None] = "001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('farms', sa.Column('village_contact_id', sa.UUID(), nullable=True))
    op.create_foreign_key(None, 'farms', 'village_contacts', ['village_contact_id'], ['id'], ondelete='SET NULL')

    # Add nullable first — existing rows have no location to backfill.
    op.add_column('weather_events', sa.Column('location', geoalchemy2.types.Geometry(geometry_type='POINT', srid=4326, dimension=2, from_text='ST_GeomFromEWKT', name='geometry', spatial_index=False), nullable=True))
    op.add_column('weather_events', sa.Column('affected_radius_km', sa.Numeric(precision=6, scale=2), nullable=True))
    op.add_column('weather_events', sa.Column('processed', sa.Boolean(), nullable=True))
    op.add_column('weather_events', sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True))

    # Backfill safe defaults for the non-geometry columns, then tighten to NOT NULL.
    op.execute("UPDATE weather_events SET affected_radius_km = 0 WHERE affected_radius_km IS NULL")
    op.execute("UPDATE weather_events SET processed = false WHERE processed IS NULL")
    op.execute("UPDATE weather_events SET created_at = now() WHERE created_at IS NULL")

    op.alter_column('weather_events', 'affected_radius_km', existing_type=sa.Numeric(precision=6, scale=2), nullable=False)
    op.alter_column('weather_events', 'processed', existing_type=sa.Boolean(), nullable=False)
    op.alter_column('weather_events', 'created_at', existing_type=sa.DateTime(timezone=True), nullable=False)
    # 'location' stays nullable — no real coordinate exists for pre-existing rows.

    op.alter_column('weather_events', 'loss_report_id',
               existing_type=sa.UUID(),
               nullable=True)
    op.create_index('idx_weather_events_location', 'weather_events', ['location'], unique=False, postgresql_using='gist')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('idx_weather_events_location', table_name='weather_events', postgresql_using='gist')
    op.alter_column('weather_events', 'loss_report_id',
               existing_type=sa.UUID(),
               nullable=False)
    op.drop_column('weather_events', 'created_at')
    op.drop_column('weather_events', 'processed')
    op.drop_column('weather_events', 'affected_radius_km')
    op.drop_column('weather_events', 'location')
    op.drop_constraint('farms_village_contact_id_fkey', 'farms', type_='foreignkey')
    op.drop_column('farms', 'village_contact_id')
