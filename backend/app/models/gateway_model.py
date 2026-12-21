from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Attempt(Base):
    """A committed reservation counts even if the process exits during inference."""

    __tablename__ = "llm_attempts"
    __table_args__ = (
        Index("ix_llm_provider_time", "provider", "reserved_at"),
        CheckConstraint("provider IN ('gemini','groq')", name="live_provider"),
        CheckConstraint(
            "elapsed_ms >= 0 AND input_tokens >= 0 AND output_tokens >= 0", name="usage_nonnegative"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(16))
    model: Mapped[str] = mapped_column(String(64))
    reserved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    reason: Mapped[str] = mapped_column(String(16))
    prompt_version: Mapped[str] = mapped_column(String(16))
    schema_version: Mapped[str] = mapped_column(String(16))
    outcome: Mapped[str] = mapped_column(String(32), server_default="reserved")
    elapsed_ms: Mapped[int | None]
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
