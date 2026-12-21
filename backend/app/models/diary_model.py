from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DiscoveryNote(Base):
    __tablename__ = "discovery_notes"
    __table_args__ = (
        UniqueConstraint("viewing_id", name="one_discovery_per_viewing"),
        CheckConstraint("revision >= 1 AND tmdb_id > 0", name="discovery_identity"),
        CheckConstraint("surprise IN ('better','as_expected','worse')", name="discovery_surprise"),
        CheckConstraint(
            "viewing_id IS NOT NULL OR (surprise IS NULL AND mismatch IS NULL AND reaction IS NULL)",
            name="discovery_outcome",
        ),
    )
    mission_id: Mapped[UUID] = mapped_column(
        ForeignKey("missions.id", ondelete="CASCADE"), primary_key=True
    )
    tmdb_id: Mapped[int] = mapped_column(primary_key=True)
    viewing_id: Mapped[UUID | None] = mapped_column(ForeignKey("viewings.id"))
    knew_before: Mapped[bool | None]
    surprise: Mapped[str | None] = mapped_column(String(16))
    mismatch: Mapped[str | None] = mapped_column(String(240))
    reaction: Mapped[str | None] = mapped_column(String(500))
    revision: Mapped[int] = mapped_column(server_default="1")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.clock_timestamp(),
        onupdate=func.clock_timestamp(),
    )
