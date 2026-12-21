from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.schemas.schedule_schema import EventReceipt
from app.schemas.scoring_schema import PredictionView
from app.schemas.viewing_schema import Input, ViewingSummary


class NoteFields(Input):
    knew_before: bool | None = Field(default=None, strict=True)
    viewing_id: UUID | None = None
    surprise: Literal["better", "as_expected", "worse"] | None = None
    mismatch: (
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True, min_length=1, max_length=240, pattern=r"^[^\x00]+$"
            ),
        ]
        | None
    ) = None
    reaction: (
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True, min_length=1, max_length=500, pattern=r"^[^\x00]+$"
            ),
        ]
        | None
    ) = None


class DiaryUpdate(NoteFields):
    revision: int = Field(
        ge=0, strict=True, description="Zero on first write. Replace all note fields."
    )

    @model_validator(mode="after")
    def needs_watch(self) -> Self:
        if not self.viewing_id and any([self.surprise, self.mismatch, self.reaction]):
            raise ValueError("A reaction requires a linked viewing")
        return self


class DiaryEntry(NoteFields):
    tmdb_id: int
    title: str
    rank: int
    fit: float | None
    coverage: float
    first_prediction: PredictionView | None
    events: list[EventReceipt]
    viewing: ViewingSummary | None
    revision: int
    updated_at: datetime | None


class Diary(BaseModel):
    mission_id: UUID
    published_at: datetime
    entries: list[DiaryEntry]
