from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from uuid import UUID

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.mission_model import Mission
from app.models.schedule_model import RecommendationEvent, Schedule
from app.schemas.mission_schema import MissionCreate

TIME_LIMIT = timedelta(seconds=90)
MAX_CALLS = 12
MAX_ATTEMPTS = 3


class MissingMission(Exception):
    pass


class MissionConflict(Exception):
    pass


class SchedulePaused(Exception):
    pass


class Stopped(Exception):
    pass


@contextmanager
def checkpoints(session: Session) -> Iterator[PostgresSaver]:
    # Same runtime database and search path. Avoid prepared statements on a pooler.
    url = session.get_bind().url.set(drivername="postgresql")
    with psycopg.connect(
        url.render_as_string(hide_password=False),
        autocommit=True,
        prepare_threshold=None,
        connect_timeout=5,
        row_factory=dict_row,
    ) as conn:
        yield PostgresSaver(conn)


def get(session: Session, key: UUID, *, lock=False) -> Mission:
    row = session.get(Mission, key, with_for_update=lock, populate_existing=True)
    if row is None:
        raise MissingMission
    return row


def history(session: Session, limit: int, offset: int, status: str | None, scheduled: bool | None):
    query = select(Mission)
    if status is not None:
        query = query.where(Mission.status == status)
    if scheduled is not None:
        query = query.where(
            Mission.scheduled_for.is_not(None) if scheduled else Mission.scheduled_for.is_(None)
        )
    return session.scalars(
        query.order_by(Mission.created_at.desc(), Mission.id.desc()).offset(offset).limit(limit)
    )


def latest_manual(session: Session) -> Mission | None:
    return session.scalar(
        select(Mission)
        .where(
            Mission.scheduled_for.is_(None),
            Mission.status == "completed",
            Mission.report["swap"].is_(None),
        )
        .order_by(Mission.completed_at.desc(), Mission.id.desc())
        .limit(1)
    )


def swaps(session: Session, source: UUID) -> list[Mission]:
    return list(
        session.scalars(
            select(Mission)
            .where(Mission.report["swap"]["source"].astext == str(source))
            .order_by(Mission.created_at, Mission.id)
        )
    )


def receipts(session: Session, keys: set[UUID]) -> set[tuple[UUID, int, str]]:
    e = RecommendationEvent
    return {
        tuple(row)
        for row in session.execute(
            select(e.mission_id, e.tmdb_id, e.kind).where(e.mission_id.in_(keys))
        )
    }


def saved(session: Session, limit: int, offset: int):
    event = RecommendationEvent
    recent = (
        select(
            event.mission_id,
            event.tmdb_id,
            event.recorded_at,
            func.row_number()
            .over(
                partition_by=event.tmdb_id,
                order_by=(event.recorded_at.desc(), event.mission_id.desc()),
            )
            .label("position"),
        )
        .where(event.kind == "saved")
        .subquery()
    )
    return session.execute(
        select(Mission, recent.c.tmdb_id, recent.c.recorded_at)
        .join(recent, Mission.id == recent.c.mission_id)
        .where(recent.c.position == 1)
        .order_by(recent.c.recorded_at.desc(), recent.c.tmdb_id)
        .offset(offset)
        .limit(limit)
    )


def create(
    session: Session,
    spec: MissionCreate,
    version: str,
    *,
    scheduled_for: datetime | None = None,
    swap: dict | None = None,
) -> tuple[Mission, bool]:
    body = spec.model_dump(mode="json", exclude={"id"})
    statement = (
        insert(Mission)
        .values(
            id=spec.id,
            scheduled_for=scheduled_for,
            spec=body,
            report={"swap": swap} if swap else {},
            graph_version=version,
            status="running",
            attempts=1,
            deadline=func.clock_timestamp() + TIME_LIMIT,
        )
        .on_conflict_do_nothing(index_elements=["id"])
        .returning(Mission.id)
    )
    inserted = session.scalar(statement)
    row = get(session, spec.id)
    if row.report.get("swap") != swap:
        raise MissionConflict("Mission ID belongs to another replacement")
    if row.scheduled_for != scheduled_for:
        raise MissionConflict("Mission ID belongs to another trigger")
    # Older requests omitted the optional specialist and context fields.
    if MissionCreate(id=spec.id, **row.spec).model_dump(exclude={"id"}, mode="json") != body:
        raise MissionConflict("Mission ID already used for a different request")
    return row, inserted is not None


def claim(session: Session, row: Mission, version: str) -> bool:
    now = session.scalar(select(func.clock_timestamp()))
    if row.status in {"completed", "cancelled", "failed"}:
        return False
    if row.graph_version != version:
        raise MissionConflict("Checkpoint belongs to another graph version")
    if row.status == "running" and now <= row.deadline:
        raise MissionConflict("Mission already running")
    if row.attempts >= MAX_ATTEMPTS:
        row.status = "failed"
        row.reason = "attempt_limit"
        clear(session, row.id)
        return False
    row.attempts += 1
    row.deadline = now + TIME_LIMIT
    row.status = "running"
    row.reason = None
    return True


def check(session: Session, row: Mission, attempt: int):
    if row.status != "running" or row.attempts != attempt:
        raise Stopped("inactive")
    if row.scheduled_for is not None:
        config = session.scalar(select(Schedule.settings).where(Schedule.id == 1))
        if not config or not config.get("enabled") or config.get("paused"):
            raise SchedulePaused()
    if session.scalar(select(func.clock_timestamp())) >= row.deadline:
        raise Stopped("deadline")


def reserve_call(session: Session, key: UUID, attempt: int) -> None:
    with session.begin():
        row = get(session, key, lock=True)
        check(session, row, attempt)
        if row.catalogue_calls >= MAX_CALLS:
            raise Stopped("catalogue_budget")
        row.catalogue_calls += 1


def cancel(session: Session, row: Mission, reason: str = "cancelled"):
    if row.status in {"running", "paused", "retryable"}:
        running = row.status == "running"
        row.status = "cancelled"
        row.reason = reason
        if not running or session.scalar(select(func.clock_timestamp())) >= row.deadline:
            clear(session, row.id)


def clear(session: Session, key: UUID) -> None:
    # Remove only this thread in the same transaction as the terminal report.
    for table in ("checkpoint_writes", "checkpoint_blobs", "checkpoints"):
        session.execute(text(f"DELETE FROM {table} WHERE thread_id=:thread"), {"thread": str(key)})
