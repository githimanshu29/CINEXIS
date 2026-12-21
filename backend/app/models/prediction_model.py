from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.movie_model import Movie


class Prediction(Base):
    """One frozen first-watch estimate per verified film. No copy of diary answers."""

    __tablename__ = "predictions"
    __table_args__ = (
        CheckConstraint("audience BETWEEN 1 AND 10", name="audience_scale"),
        CheckConstraint(
            "fit BETWEEN 0 AND 1 AND coverage BETWEEN 0 AND 1 AND ((coverage = 0) = (fit IS NULL))",
            name="fit_coverage",
        ),
        CheckConstraint("profile_version >= 0", name="prediction_version"),
    )

    tmdb_id: Mapped[int] = mapped_column(ForeignKey(Movie.tmdb_id), primary_key=True)
    predicted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    profile_version: Mapped[int] = mapped_column(BigInteger)
    rules_version: Mapped[str] = mapped_column(String(16))
    scorer_version: Mapped[str] = mapped_column(String(16))
    features: Mapped[dict] = mapped_column(JSONB)
    audience: Mapped[float | None]
    fit: Mapped[float | None]
    coverage: Mapped[float]
