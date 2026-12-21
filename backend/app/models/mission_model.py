from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Mission(Base):
    __tablename__ = "missions"
    __table_args__ = (
        UniqueConstraint("scheduled_for", name="mission_slot"),
        CheckConstraint(
            "status IN ('running','paused','retryable','completed','cancelled','failed')",
            name="mission_status",
        ),
        CheckConstraint(
            "attempts BETWEEN 1 AND 3 AND catalogue_calls BETWEEN 0 AND 12", name="mission_limits"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    spec: Mapped[dict] = mapped_column(JSONB)
    graph_version: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    attempts: Mapped[int]
    catalogue_calls: Mapped[int] = mapped_column(server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    report: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    reason: Mapped[str | None] = mapped_column(String(64))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
