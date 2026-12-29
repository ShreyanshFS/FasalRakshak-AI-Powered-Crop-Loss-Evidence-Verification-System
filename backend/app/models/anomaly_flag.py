import uuid
from datetime import datetime

from sqlalchemy import text, DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class AnomalyFlag(Base):
    __tablename__ = "anomaly_flags"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()")
    )
    loss_report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("loss_reports.id", ondelete="CASCADE"), nullable=False
    )
    # e.g. 'image_duplicate' | 'location_mismatch' | 'blur_warning' | 'timestamp_suspicious'
    flag_type: Mapped[str] = mapped_column(String(50), nullable=False)
    # 'info' | 'warning' | 'critical'
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    score: Mapped[float | None] = mapped_column(Numeric(9, 3), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    loss_report: Mapped["LossReport"] = relationship(back_populates="anomaly_flags")  # type: ignore[name-defined]