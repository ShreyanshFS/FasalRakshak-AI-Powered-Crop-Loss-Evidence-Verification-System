import uuid
from datetime import datetime

from sqlalchemy import text, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

# model_version values for rows where no trained model looked at the photo.
# "v1.0.0-pretrained" rows came from a model with a random final layer.
NO_MODEL = "none"
_UNTRAINED_VERSIONS = {NO_MODEL, "v1.0.0-pretrained"}


class AIAssessment(Base):
    __tablename__ = "ai_assessments"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()")
    )
    loss_report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("loss_reports.id", ondelete="CASCADE"), nullable=False
    )
    crop_prediction: Mapped[str] = mapped_column(String(50), nullable=False)
    damage_type: Mapped[str] = mapped_column(String(100), nullable=False)
    damage_percentage: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)
    confidence: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)
    model_version: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    loss_report: Mapped["LossReport"] = relationship(back_populates="ai_assessments")  # type: ignore[name-defined]

    @property
    def damage_assessed(self) -> bool:
        return self.model_version not in _UNTRAINED_VERSIONS
