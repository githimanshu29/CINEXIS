from datetime import date, datetime
from typing import Literal, Self
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, model_validator

from app.schemas.mission_schema import Agent, MissionTemplate, Status
from app.schemas.scoring_schema import FilmId
from app.schemas.viewing_schema import Input


class ScheduleSettings(Input):
    enabled: bool = Field(default=False, strict=True)
    paused: bool = Field(default=False, strict=True)
    timezone: str = Field(default="UTC", min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_+/-]+$")
    local_time: str = Field(default="19:00", pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    frequency: Literal["daily", "weekly"] = "daily"
    weekday: int | None = Field(
        default=None, strict=True, ge=0, le=6, description="Weekly only. Monday is 0, Sunday is 6."
    )
    mission: MissionTemplate = Field(default_factory=MissionTemplate)

    @model_validator(mode="after")
    def valid_calendar(self) -> Self:
        try:
            ZoneInfo(self.timezone)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise ValueError("Unknown IANA timezone") from exc
        if (self.frequency == "weekly") != (self.weekday is not None):
            raise ValueError("Supply weekday only for weekly schedules")
        if self.paused and not self.enabled:
            raise ValueError("Only an enabled schedule can be paused")
        return self


class ScheduleUpdate(Input):
    revision: int = Field(ge=0, strict=True)
    settings: ScheduleSettings


class ScheduleView(ScheduleUpdate):
    next_run_at: datetime | None
    last_mission_id: UUID | None
    last_slot: datetime | None
    last_status: Status | None


class Event(Input):
    tmdb_id: FilmId
    kind: Literal["shown", "dismissed", "saved", "ignored"]
    position: int | None = Field(default=None, ge=1, le=5, strict=True)
    reason: Literal["wrong_mood", "unavailable", "already_seen", "never_show_again"] | None = None

    @model_validator(mode="after")
    def only_on_display(self) -> Self:
        if self.reason is not None and self.kind != "dismissed":
            raise ValueError("Only dismissed events have a dismissal reason")
        if self.position is not None and self.kind != "shown":
            raise ValueError("Only shown events can specify a position")
        return self


class EventReceipt(Event):
    mission_id: UUID
    recorded_at: datetime


class DailyActivity(BaseModel):
    day: date
    timezone: str
    manual: int = 0
    scheduled: int = 0
    statuses: dict[Status, int] = Field(default_factory=dict)
    attempts: int = 0
    catalogue_calls: int = 0
    published_cards: int = 0
    distinct_films: int = 0
    agent_runs: dict[Agent, int] = Field(default_factory=dict)
    shown: int = 0
    dismissed: int = 0
    saved: int = 0
    ignored: int = 0
