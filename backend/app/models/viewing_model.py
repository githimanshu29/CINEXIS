from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, String, false, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.movie_model import Movie


class Viewing(Base):
    __tablename__ = "viewings"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="viewing_revision"),
        CheckConstraint("status IN ('finished', 'stopped', 'watching')", name="viewing_status"),
        CheckConstraint(
            "rating BETWEEN 1 AND 10 AND rating * 2 = floor(rating * 2)", name="rating_scale"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    tmdb_id: Mapped[int | None] = mapped_column(
        ForeignKey(Movie.tmdb_id, name="fk_viewings_tmdb_id"), index=True
    )
    title: Mapped[str] = mapped_column(String(250))
    status: Mapped[str] = mapped_column(String(16))
    revision: Mapped[int] = mapped_column(server_default="1")
    outcome_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    check_in_dismissed: Mapped[bool] = mapped_column(server_default=false())
    rating: Mapped[float | None]
    watched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Answer(Base):
    __tablename__ = "viewing_answers"
    __table_args__ = (CheckConstraint("minute BETWEEN 0 AND 1000", name="answer_minute"),)

    viewing_id: Mapped[UUID] = mapped_column(
        ForeignKey("viewings.id", ondelete="CASCADE"), primary_key=True
    )
    question_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    choices: Mapped[list[str]] = mapped_column(JSONB)
    impact: Mapped[str | None] = mapped_column(String(16))
    minute: Mapped[int | None]
    scene_cue: Mapped[str | None] = mapped_column(String(180))
    revision: Mapped[int] = mapped_column(default=1)
    created_version: Mapped[int] = mapped_column(BigInteger, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
