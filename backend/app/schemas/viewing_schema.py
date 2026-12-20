from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

Status = Literal["watching", "stopped", "finished"]
Impact = Literal["helped", "hurt", "mixed", "unsure"]
Rating = Annotated[float, Field(strict=True, ge=1, le=10, multiple_of=0.5)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ViewingCreate(Input):
    id: UUID = Field(default_factory=uuid4, description="Reuse on retry. A rewatch gets a new ID.")
    title: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=250, pattern=r"^[^\x00]+$"
        ),
    ]
    status: Status
    watched_at: AwareDatetime | None = None
    rating: Rating | None = None


class Question(BaseModel):
    id: str
    prompt: str
    options: tuple[str, ...]
    multiple: bool = False
    ask_impact: bool = False


class AnswerInput(Input):
    choices: list[str] = Field(min_length=1, max_length=12)
    impact: Impact | None = None


class SavedAnswer(AnswerInput):
    model_config = ConfigDict(from_attributes=True)
    question_id: str
    revision: int
    updated_at: datetime


class ViewingResponse(ViewingCreate):
    recorded_at: datetime
    answers: list[SavedAnswer]
    suggested_question_id: str | None
    remaining_questions: list[Question]
