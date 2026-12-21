from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Schedule(Base):
    __tablename__ = "discovery_schedule"
    __table_args__ = (CheckConstraint("id = 1 AND revision >= 0", name="single_schedule"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    revision: Mapped[int] = mapped_column(server_default="0")
    settings: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RecommendationEvent(Base):
    __tablename__ = "recommendation_events"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('shown','dismissed','saved','ignored') AND tmdb_id > 0",
            name="recommendation_event_kind",
        ),
        CheckConstraint(
            "position IS NULL OR (kind = 'shown' AND position BETWEEN 1 AND 5)",
            name="display_position",
        ),
        CheckConstraint(
            "reason IS NULL OR (kind = 'dismissed' AND reason IN "
            "('wrong_mood','unavailable','already_seen','never_show_again'))",
            name="dismissal_reason",
        ),
    )
    mission_id: Mapped[UUID] = mapped_column(
        ForeignKey("missions.id", ondelete="CASCADE"), primary_key=True
    )
    tmdb_id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(12), primary_key=True)
    position: Mapped[int | None]
    reason: Mapped[str | None] = mapped_column(String(20))
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
