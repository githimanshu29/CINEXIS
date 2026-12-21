from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.mission_model import Mission
from app.models.schedule_model import RecommendationEvent, Schedule
from app.schemas.schedule_schema import Event


def now(session: Session) -> datetime:
    return session.scalar(select(func.clock_timestamp()))


def settings(session: Session, *, lock: bool = False) -> Schedule:
    if lock:
        session.execute(insert(Schedule).values(id=1).on_conflict_do_nothing())
    return session.get(Schedule, 1, with_for_update=lock, populate_existing=True) or Schedule(
        id=1, settings={}, revision=0
    )


def latest(session: Session, *, active=False, published=False) -> Mission | None:
    query = select(Mission).where(Mission.scheduled_for.is_not(None))
    if active:
        query = query.where(
            Mission.status.in_(["running", "paused", "retryable"])
        ).with_for_update()
    if published:
        query = query.where(Mission.status == "completed")
    return session.scalar(query.order_by(Mission.scheduled_for.desc()).limit(1))


def record(session: Session, key: UUID, event: Event) -> RecommendationEvent:
    session.execute(
        insert(RecommendationEvent)
        .values(mission_id=key, **event.model_dump())
        .on_conflict_do_nothing()
    )
    return session.get(RecommendationEvent, (key, event.tmdb_id, event.kind))


def suppressed(session: Session, ids: set[int], scheduled: bool) -> dict[int, str]:
    query = select(
        RecommendationEvent.tmdb_id, RecommendationEvent.kind, RecommendationEvent.reason
    ).where(RecommendationEvent.tmdb_id.in_(ids))
    reasons = {}
    for key, kind, reason in session.execute(query):
        if kind == "dismissed" and reason not in ("wrong_mood", "unavailable"):
            reasons[key] = "dismissed"
        elif scheduled and kind == "shown":
            reasons.setdefault(key, "already_shown")
    return reasons


def runs(session: Session, start: datetime, end: datetime):
    return session.scalars(
        select(Mission).where(Mission.created_at >= start, Mission.created_at < end)
    )


def counts(session: Session, start: datetime, end: datetime):
    return dict(
        session.execute(
            select(RecommendationEvent.kind, func.count())
            .where(RecommendationEvent.recorded_at >= start, RecommendationEvent.recorded_at < end)
            .group_by(RecommendationEvent.kind)
        ).all()
    )
