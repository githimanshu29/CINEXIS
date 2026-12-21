from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.memory.dimensions import DIMENSIONS
from app.schemas.movie_schema import TmdbId
from app.schemas.profile_schema import Dimension, PreviewRequest
from app.schemas.viewing_schema import Input

FilmId = Annotated[TmdbId, Field(strict=True)]
Audience = Annotated[float, Field(strict=True, ge=1, le=10)]


class Observation(Input):
    level: str = Field(max_length=32)
    reliability: float = Field(default=1, strict=True, ge=0, le=1)


class FilmInput(Input):
    """Self-authored observations and an optional permitted audience rating on 1-10."""

    features: dict[Dimension, Observation] = Field(default_factory=dict)
    audience: Audience | None = None

    @model_validator(mode="after")
    def validate_levels(self) -> Self:
        for dim, observation in self.features.items():
            if observation.level not in DIMENSIONS[dim][1]:
                raise ValueError(f"Invalid {dim} level. Use {DIMENSIONS[dim][1]} or omit it.")
        return self


class Candidate(FilmInput):
    tmdb_id: FilmId


class Pool(Input):
    candidates: list[Candidate] = Field(max_length=50)
    exclude: list[FilmId] = Field(default_factory=list, max_length=500)
    limit: int = Field(default=5, strict=True, ge=1, le=5)

    @model_validator(mode="after")
    def reject_conflicting_duplicates(self) -> Self:
        seen = {}
        for film in self.candidates:
            if seen.setdefault(film.tmdb_id, film) != film:
                raise ValueError("Conflicting observations for one movie ID")
        return self


class PreviewPool(Pool):
    history: PreviewRequest
    seen: list[FilmId] = Field(default_factory=list, max_length=500)
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "history": {
                        "viewings": [
                            {
                                "status": "finished",
                                "answers": {
                                    "pacing": {"choices": ["slow"]},
                                    "psychological_tension": {"choices": ["intense"]},
                                },
                            }
                        ]
                    },
                    "candidates": [
                        {
                            "tmdb_id": 301,
                            "features": {
                                "pacing": {"level": "slow"},
                                "psychological_tension": {"level": "moderate", "reliability": 0.5},
                            },
                        },
                        {"tmdb_id": 302, "features": {"pacing": {"level": "fast"}}},
                        {"tmdb_id": 303, "audience": 8.2},
                    ],
                }
            ]
        }
    )


class Source(BaseModel):
    viewing_id: UUID
    question_id: str
    revision: int


class Contribution(BaseModel):
    dimension: Dimension
    preference_status: str
    has_contradiction: bool
    sources: list[Source]
    preference_reliability: float
    film_reliability: float
    weight: float
    compatibility: float
    weighted_match: float


class ScoredMovie(BaseModel):
    rank_before_diversity: int | None = None
    tmdb_id: int
    fit: float | None
    coverage: float
    basis: Literal["personal", "audience", "unscored"]
    audience: float | None
    explanation: str
    contributions: list[Contribution]
    skipped: dict[Dimension, str]


class Shortlist(BaseModel):
    profile_version: int | None
    rules_version: str
    scorer_version: str
    identity_source: Literal["caller_supplied"] = "caller_supplied"
    results: list[ScoredMovie]
    excluded: dict[int, str]
    duplicates: int
    eligible: int


class PredictionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    tmdb_id: int
    predicted_at: datetime
    profile_version: int
    rules_version: str
    scorer_version: str
    fit: float | None
    coverage: float
    audience: float | None
