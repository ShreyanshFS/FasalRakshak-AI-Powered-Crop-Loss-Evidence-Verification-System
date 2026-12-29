import uuid
from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import text, DateTime, ForeignKey, Index, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class Farm(Base):
    __tablename__ = "farms"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()")
    )
    farmer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    farm_name: Mapped[str] = mapped_column(String(100), nullable=False)
    area_acres: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    village: Mapped[str] = mapped_column(String(100), nullable=False)
    district: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    # PostGIS Point geometry — EPSG:4326 (WGS84)
    location: Mapped[object] = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    village_contact_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("village_contacts.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    farmer: Mapped["User"] = relationship(back_populates="farms")  # type: ignore[name-defined]
    crops: Mapped[list["Crop"]] = relationship(back_populates="farm")  # type: ignore[name-defined]
    loss_reports: Mapped[list["LossReport"]] = relationship(back_populates="farm")  # type: ignore[name-defined]
    village_contact: Mapped["VillageContact | None"] = relationship(back_populates="farms")  # type: ignore[name-defined]

    __table_args__ = (
        Index("idx_farms_farmer", "farmer_id"),
    )
