from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Viewing(Base):
    __tablename__ = "viewings"
    __table_args__ = (
        CheckConstraint("status IN ('finished', 'stopped', 'watching')", name="viewing_status"),
        CheckConstraint(
            "rating BETWEEN 1 AND 10 AND rating * 2 = floor(rating * 2)", name="rating_scale"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(250))
    status: Mapped[str] = mapped_column(String(16))
    rating: Mapped[float | None]
    watched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Answer(Base):
    __tablename__ = "viewing_answers"

    viewing_id: Mapped[UUID] = mapped_column(
        ForeignKey("viewings.id", ondelete="CASCADE"), primary_key=True
    )
    question_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    choices: Mapped[list[str]] = mapped_column(JSONB)
    impact: Mapped[str | None] = mapped_column(String(16))
    revision: Mapped[int] = mapped_column(default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
