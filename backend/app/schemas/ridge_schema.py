"""Evaluation-only contracts. No client-supplied taste aggregates, notes or fitted state."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.evaluation_schema import ErrorRow, Outcome
from app.schemas.scoring_schema import Candidate
from app.schemas.viewing_schema import AnswerInput, Input, Rating


class FirstWatch(Candidate):
    rating: Rating | None
    answers: dict[str, AnswerInput] = Field(default_factory=dict, max_length=20)


class FrozenOutcome(Outcome):
    fit: float | None = Field(ge=0, le=1)
    coverage: float = Field(ge=0, le=1)
    scorer_version: str
    rules_version: str


def sample_rows() -> list[dict]:
    # Invented observations. Include two mismatches with the same audience score.
    return [
        {
            "tmdb_id": i,
            "audience": audience,
            "rating": rating,
            "features": {"pacing": {"level": pace}},
            "answers": {"pacing": {"choices": ["slow"]}},
        }
        for i, (audience, rating, pace) in enumerate(
            [
                (6, 7, "slow"),
                (6, 5, "fast"),
                (7, 8, "slow"),
                (7, 6, "fast"),
                (8, 9, "slow"),
                (8, 7, "fast"),
                (5, 6, "steady"),
                (9, 8, "slow"),
            ],
            start=101,
        )
    ]


class RidgePreview(Input):
    rows: list[FirstWatch] = Field(max_length=40)
    model_config = ConfigDict(json_schema_extra={"examples": [{"rows": sample_rows()}]})

    @model_validator(mode="after")
    def one_per_movie(self) -> Self:
        if len({r.tmdb_id for r in self.rows}) != len(self.rows):
            raise ValueError("Use a single first viewing for each film")
        return self


class Fold(ErrorRow):
    fit: float | None
    coverage: float
    ridge_train_count: int
    ridge: float | None
    ridge_error: float | None
    ridge_skip: str | None
    error_delta: float | None


class RidgeReport(BaseModel):
    protocol: Literal["leave_one_film_out", "as_of_prediction"]
    version: str
    sklearn_version: str
    features: list[str]
    alpha: float
    warmup: int
    total: int
    skipped: dict[int, str]
    raw_count: int
    raw_mae: float | None
    calibrated_count: int
    calibrated_mae: float | None
    ridge_count: int
    ridge_mae: float | None
    zero_shot_count: Literal[0] = 0
    zero_shot_mae: None = None
    zero_shot_skip: Literal["no_frozen_zero_shot_ratings"] = "no_frozen_zero_shot_ratings"
    paired_count: int
    paired_raw_mae: float | None
    paired_calibrated_mae: float | None
    paired_ridge_mae: float | None
    mean_error_delta: float | None
    leave_one_error_out_range: tuple[float, float] | None
    rows: list[Fold]
    warnings: list[str]
