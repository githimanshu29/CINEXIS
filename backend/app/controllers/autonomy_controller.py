from datetime import date
from uuid import UUID

from fastapi import HTTPException

from app.config.database import DatabaseSession
from app.schemas.mission_schema import MissionView
from app.schemas.schedule_schema import (
    DailyActivity,
    Event,
    EventReceipt,
    ScheduleUpdate,
    ScheduleView,
)
from app.services import schedule_service


def get(session: DatabaseSession) -> ScheduleView:
    return schedule_service.read(session)


def put(data: ScheduleUpdate, session: DatabaseSession) -> ScheduleView:
    """Replace the schedule using the revision returned by GET. Run Now uses POST /missions."""
    return schedule_service.update(session, data)


def latest(session: DatabaseSession) -> MissionView | None:
    """Most recent completed scheduled shortlist, or null before first publication."""
    return schedule_service.latest(session)


def event(mission_id: UUID, data: Event, session: DatabaseSession) -> EventReceipt:
    return schedule_service.record(session, mission_id, data)


def daily(session: DatabaseSession, day: date | None = None) -> DailyActivity:
    """Current totals for missions started on this local day and events recorded that day."""
    if day and day.year not in range(2, 9999):
        raise HTTPException(422, "Date outside supported range")
    return schedule_service.daily(session, day)
