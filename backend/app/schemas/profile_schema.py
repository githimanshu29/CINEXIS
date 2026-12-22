from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.viewing_schema import AnswerInput, Input, Status


class Dimension(StrEnum):
    TENSION = "psychological_tension"
    COMPLEXITY = "narrative_complexity"
    PACING = "pacing"
    EMOTION = "emotional_intensity"
    ENDING = "ending_ambiguity"


class PreferenceEdit(Input):
    choice: str | None = Field(
        description="Use an option from the dimension's choices. Null removes only the explicit correction."
    )


class PreviewViewing(Input):
    status: Status
    answers: dict[str, AnswerInput] = Field(max_length=20)


class PreviewRequest(Input):
    viewings: list[PreviewViewing] = Field(max_length=50)
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "viewings": [
                        {
                            "status": "finished",
                            "answers": {
                                "liked": {"choices": ["pacing"]},
                                "pacing": {"choices": ["slow"]},
                                "ending": {"choices": ["ambiguous"], "impact": "helped"},
                            },
                        },
                        {"status": "finished", "answers": {"pacing": {"choices": ["fast"]}}},
                    ]
                }
            ]
        }
    }


class Evidence(BaseModel):
    viewing_id: UUID
    question_id: str
    revision: int
    updated_at: datetime | None
    choice: str | None
    direction: Literal["for", "against", "unclear"]
    reason: str


class Preference(BaseModel):
    choices: tuple[str, ...]
    preferred: str | None
    status: Literal["unknown", "provisional", "consistent", "conflicted", "explicit"]
    has_contradiction: bool
    evidence_count: int
    supporting_views: int
    opposing_views: int
    evidence: list[Evidence]


class TasteProfile(BaseModel):
    version: int | None
    rules_version: str = "1"
    preferences: dict[Dimension, Preference]


class EvidenceSource(BaseModel):
    title: str
    tmdb_id: int | None
    watched_at: datetime | None
    recorded_at: datetime


class ProfileDetail(TasteProfile):
    """Owner-facing context only. Scoring and synthetic previews use TasteProfile."""

    version: int
    sources: dict[UUID, EvidenceSource]
    forgotten_through: dict[Dimension, int]
