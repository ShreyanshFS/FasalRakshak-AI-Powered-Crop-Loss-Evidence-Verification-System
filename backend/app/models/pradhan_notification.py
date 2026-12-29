import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, UniqueConstraint, String, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

class PradhanNotification(Base):
    """Phase 7.4 — Pradhan notification record for a PMFBY handoff batch."""
    __tablename__ = "pradhan_notifications"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()")
    )
    village_contact_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("village_contacts.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    __table_args__ = (UniqueConstraint("batch_id", "village_contact_id", name="uq_batch_contact"),)
    attempts: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    claim_count: Mapped[int] = mapped_column(Integer, nullable=False)
    message: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Phase D — dispatch tracking. NULL = not yet sent. Set once the SNS
    # publish call succeeds, so the dispatch worker can safely re-poll
    # WHERE dispatched_at IS NULL without ever double-sending a village.
    dispatched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Populated only on a permanent (non-retryable) failure, e.g. missing/
    # invalid phone number on the linked VillageContact. Left NULL on
    # success or on a transient failure that's still eligible for retry.
    dispatch_error: Mapped[str | None] = mapped_column(String, nullable=True)

    # Relationship to the village contact
    village_contact: Mapped["VillageContact"] = relationship()  # type: ignore[name-defined]
