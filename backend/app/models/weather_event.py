import uuid
from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import text, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class WeatherEvent(Base):
    __tablename__ = "weather_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()")
    )
    # Nullable now: a weather event can be detected BEFORE any loss report exists.
    # It gets linked once a draft LossReport is auto-generated from it (Task 3).
    loss_report_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("loss_reports.id", ondelete="CASCADE"), nullable=True
    )

    # NEW: where the event was detected (center point of the polled grid cell/region)
    location: Mapped[object] = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    # NEW: radius used for the PostGIS farm-matching query in Task 2 (km)
    affected_radius_km: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=10.0)
    # NEW: prevents re-matching farms against the same event on every poll cycle
    processed: Mapped[bool] = mapped_column(default=False, nullable=False)

    rainfall_mm: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    max_temperature: Mapped[float | None] = mapped_column(Numeric(4, 1), nullable=True)
    wind_speed_kmh: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    event_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    anomaly_score: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    source: Mapped[str] = mapped_column(String(50), default="Open-Meteo API", nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    loss_report: Mapped["LossReport | None"] = relationship(back_populates="weather_events")  # type: ignore[name-defined]
