from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.movie_schema import Title
from app.schemas.profile_schema import PreviewRequest
from app.schemas.scoring_schema import Candidate, FilmId
from app.schemas.viewing_schema import Input

Year = Annotated[int, Field(strict=True, ge=1880, le=2200)]
Language = Annotated[str, Field(pattern=r"^[a-z]{2}$")]
Runtime = Annotated[int, Field(strict=True, ge=1, le=1000)]
Intent = Literal["filters", "thriller", "investigation"]
Status = Literal["running", "paused", "retryable", "completed", "cancelled", "failed"]


class Criteria(Input):
    intent: Intent = "thriller"
    year_from: Year | None = None
    year_to: Year | None = None
    original_language: Language | None = None
    max_runtime: Runtime | None = None
    exclude: list[FilmId] = Field(default_factory=list, max_length=500)
    limit: int = Field(default=5, strict=True, ge=1, le=5)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.year_from and self.year_to and self.year_from > self.year_to:
            raise ValueError("year_from exceeds year_to")
        return self


class MissionCreate(Criteria):
    id: UUID = Field(default_factory=uuid4, description="Reuse this ID on a retry.")
    pause_after_search: bool = Field(default=False, strict=True)
    observations: list[Candidate] = Field(
        default_factory=list,
        max_length=50,
        description="Optional self-authored features keyed to verified results. Never sent to TMDB.",
    )

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len({film.tmdb_id for film in self.observations}) != len(self.observations):
            raise ValueError("Supply observations once per movie")
        return self


class MissionPreview(Criteria):
    history: PreviewRequest = Field(default_factory=lambda: PreviewRequest(viewings=[]))
    seen: list[FilmId] = Field(default_factory=list, max_length=500)
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "intent": "investigation",
                    "max_runtime": 120,
                    "history": {
                        "viewings": [
                            {"status": "finished", "answers": {"pacing": {"choices": ["slow"]}}}
                        ]
                    },
                }
            ]
        }
    )


class Film(Input):
    tmdb_id: FilmId
    title: Title
    year: Year | None
    language: Language | None
    runtime: Runtime | None
    thriller: bool = Field(strict=True)
    keywords: dict[str, str]


class Nomination(Input):
    tmdb_id: FilmId
    evidence: list[str]


class Step(BaseModel):
    node: str
    action: str
    tmdb_id: int | None = None
    elapsed_ms: int


class Card(BaseModel):
    tmdb_id: int
    title: str
    year: int | None
    language: str | None
    runtime: int | None
    evidence: list[str]
    fit: float | None
    coverage: float
    basis: str
    explanation: str
    unknown: list[str]
    caution: str | None


class Failure(BaseModel):
    attempt: int
    node: str
    reason: str


class MissionView(BaseModel):
    id: UUID | None
    source: Literal["fixture", "tmdb"]
    status: Status
    graph_version: str
    specialist_version: str | None = None
    rules_version: str | None = None
    scorer_version: str | None = None
    branch: Literal["thriller", "direct"] | None = None
    attempts: int
    catalogue_calls: int
    trace: list[Step]
    failures: list[Failure] = Field(default_factory=list)
    rejected: dict[int, str]
    results: list[Card]
    reason: str | None
    profile_version: int | None = None
    created_at: datetime | None = None
    completed_at: datetime | None = None
