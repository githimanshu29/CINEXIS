from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.scoring_schema import Audience, FilmId
from app.schemas.viewing_schema import Input, Rating


class RatingPair(Input):
    tmdb_id: FilmId
    audience: Audience | None
    rating: Rating | None


class Retrospective(Input):
    rows: list[RatingPair] = Field(max_length=500)
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "rows": [
                        {"tmdb_id": 101, "audience": 5, "rating": 6},
                        {"tmdb_id": 202, "audience": 6, "rating": 7},
                        {"tmdb_id": 303, "audience": 7, "rating": 8},
                        {"tmdb_id": 404, "audience": 8, "rating": 9},
                    ]
                }
            ]
        }
    )

    @model_validator(mode="after")
    def one_per_movie(self) -> Self:
        if len({row.tmdb_id for row in self.rows}) != len(self.rows):
            raise ValueError("Use one first-watch row per film")
        return self


class Outcome(RatingPair):
    predicted_at: datetime
    recorded_at: datetime | None
    outcome_updated_at: datetime | None = None

    @property
    def available_at(self) -> datetime | None:
        return self.outcome_updated_at or self.recorded_at

    watched_at: datetime | None
    status: str | None


class ErrorRow(BaseModel):
    tmdb_id: int
    actual: float
    raw: float
    raw_error: float
    train_count: int
    calibrated: float | None
    calibrated_error: float | None
    calibration_skip: str | None


class Report(BaseModel):
    protocol: Literal["leave_one_film_out", "as_of_prediction"]
    total: int
    skipped: dict[int, str]
    raw_count: int
    raw_mae: float | None
    paired_count: int
    paired_raw_mae: float | None
    paired_calibrated_mae: float | None
    rows: list[ErrorRow]
    warnings: list[str]
