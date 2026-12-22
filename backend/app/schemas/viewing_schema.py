from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.movie_schema import Title, TmdbId

Status = Literal["watching", "stopped", "finished"]
Impact = Literal["helped", "hurt", "mixed", "unsure"]
Rating = Annotated[float, Field(strict=True, ge=1, le=10, multiple_of=0.5)]
ExpectedVersion = Annotated[int | None, Field(ge=0)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ViewingFields(Input):
    id: UUID = Field(default_factory=uuid4, description="Reuse on retry. A rewatch gets a new ID.")
    status: Status
    watched_at: AwareDatetime | None = None
    rating: Rating | None = None


class ViewingCreate(ViewingFields):
    """Choose a verified film by tmdb_id or log a free-form title, never both."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"tmdb_id": 157336, "status": "finished", "rating": 9},
                {"title": "My short film", "status": "stopped"},
            ]
        }
    )
    tmdb_id: Annotated[TmdbId, Field(strict=True)] | None = None
    title: Title | None = None

    @model_validator(mode="after")
    def require_one_identity(self) -> Self:
        if (self.title is None) == (self.tmdb_id is None):
            raise ValueError("Provide exactly one of title or tmdb_id")
        return self


class ViewingEdit(Input):
    discard_incompatible_at_version: int | None = Field(
        default=None,
        ge=0,
        strict=True,
        description="Optional current profile version to authorize removing answers invalidated by a status change.",
    )
    revision: int = Field(ge=1, strict=True)
    status: Status | None = None
    rating: Rating | None = None
    watched_at: AwareDatetime | None = None
    check_in_dismissed: bool | None = Field(default=None, strict=True)

    @model_validator(mode="after")
    def validate_patch(self) -> Self:
        if not self.model_fields_set - {"revision", "discard_incompatible_at_version"}:
            raise ValueError("Supply at least one change")
        for name in ("status", "check_in_dismissed"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class Question(BaseModel):
    id: str
    prompt: str
    options: tuple[str, ...]
    multiple: bool = False
    ask_impact: bool = False
    accepts_scene: bool = False


class AnswerInput(Input):
    choices: list[str] = Field(min_length=1, max_length=15)
    impact: Impact | None = None
    minute: int | None = Field(default=None, strict=True, ge=0, le=1000)
    scene_cue: (
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True, min_length=1, max_length=180, pattern=r"^[^\x00]+$"
            ),
        ]
        | None
    ) = None


class SavedAnswer(AnswerInput):
    model_config = ConfigDict(from_attributes=True)
    question_id: str
    revision: int
    updated_at: datetime


class ViewingSummary(ViewingFields):
    model_config = ConfigDict(from_attributes=True)
    title: Title
    tmdb_id: TmdbId | None
    recorded_at: datetime
    revision: int
    outcome_updated_at: datetime | None
    check_in_dismissed: bool


class LearningSignal(BaseModel):
    question_id: str
    dimension: str
    direction: Literal["for", "against", "unclear"]
    reason: str
    current_preference: str | None
    status: str
    has_contradiction: bool


class PreferenceSummary(BaseModel):
    preferred: str | None
    status: Literal["unknown", "provisional", "consistent", "conflicted", "explicit"]
    has_contradiction: bool
    evidence_count: int
    supporting_views: int
    opposing_views: int


class ViewingResponse(ViewingSummary):
    preference_summary: dict[str, PreferenceSummary]
    answered_questions: list[Question]
    profile_version: int
    learning: list[LearningSignal]
    question_version: str = "2"
    answers: list[SavedAnswer]
    suggested_question_id: str | None
    remaining_questions: list[Question]
