import uuid
from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import text, DateTime, ForeignKey, Index, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class LossReport(Base):
    __tablename__ = "loss_reports"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()")
    )
    submission_id: Mapped[str | None] = mapped_column(String(100))
    pending_evidence: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    next_dispatch: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    farmer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farms.id"), nullable=False
    )
    crop_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("crops.id"), nullable=False
    )
    incident_type: Mapped[str] = mapped_column(String(100), nullable=False)
    incident_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reported_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # PostGIS Point — EPSG:4326 (WGS84)
    location: Mapped[object] = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="submitted", nullable=False)
    priority: Mapped[str] = mapped_column(String(20), default="medium", nullable=False)
    confidence_score: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    evidence_checks: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))

    # RGB VARI is informational. Historical NDVI provenance is unknown.
    drone_image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    rgb_vari: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    ndvi_score: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    farmer: Mapped["User"] = relationship(back_populates="loss_reports")  # type: ignore[name-defined]
    farm: Mapped["Farm"] = relationship(back_populates="loss_reports")  # type: ignore[name-defined]
    crop: Mapped["Crop"] = relationship(back_populates="loss_reports")  # type: ignore[name-defined]
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="loss_report", cascade="all, delete-orphan")  # type: ignore[name-defined]
    ai_assessments: Mapped[list["AIAssessment"]] = relationship(back_populates="loss_report", cascade="all, delete-orphan")  # type: ignore[name-defined]
    weather_events: Mapped[list["WeatherEvent"]] = relationship(back_populates="loss_report", cascade="all, delete-orphan")  # type: ignore[name-defined]
    anomaly_flags: Mapped[list["AnomalyFlag"]] = relationship(back_populates="loss_report", cascade="all, delete-orphan")  # type: ignore[name-defined]
    case_history: Mapped[list["CaseHistory"]] = relationship(back_populates="loss_report", cascade="all, delete-orphan")  # type: ignore[name-defined]

    __table_args__ = (
        Index("uq_farmer_submission", "farmer_id", "submission_id", unique=True),
        Index("idx_loss_reports_status", "status"),
    )
