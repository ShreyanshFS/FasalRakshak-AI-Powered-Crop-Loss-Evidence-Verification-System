import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class VillageContact(Base):
    """Phase 7.1 — Pradhan (village head) contact data, keyed by village/district/state."""
    __tablename__ = "village_contacts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("uuid_generate_v4()")
    )
    village: Mapped[str] = mapped_column(String(100), nullable=False)
    district: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    pradhan_name: Mapped[str] = mapped_column(String(100), nullable=False)
    pradhan_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    sms_opt_in: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    farms: Mapped[list["Farm"]] = relationship(back_populates="village_contact")  # type: ignore[name-defined]

    __table_args__ = (
        UniqueConstraint("village", "district", "state", name="uq_village_contacts_location"),
    )
