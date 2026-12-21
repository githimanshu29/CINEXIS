"""Short schedule transactions. Graph execution starts only after the claim commits."""

from datetime import date
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.agents.registry import REGISTRY
from app.config.database import Settings
from app.orchestration import mission_graph
from app.repositories import mission_repository as missions
from app.repositories import schedule_repository as repo
from app.scheduling.calendar import bounds, surrounding
from app.schemas.mission_schema import MissionCreate, MissionView
from app.schemas.schedule_schema import (
    DailyActivity,
    Event,
    EventReceipt,
    ScheduleSettings,
    ScheduleUpdate,
    ScheduleView,
)
from app.services import mission_service
from app.services.tmdb import TmdbClient


def _view(session, row):
    latest = repo.latest(session)
    return ScheduleView(
        revision=row.revision,
        settings=row.settings,
        next_run_at=row.next_run_at,
        last_mission_id=latest.id if latest else None,
        last_slot=latest.scheduled_for if latest else None,
        last_status=latest.status if latest else None,
    )


def read(session: Session) -> ScheduleView:
    return _view(session, repo.settings(session))


def update(session: Session, data: ScheduleUpdate) -> ScheduleView:
    with session.begin():
        row = repo.settings(session, lock=True)
        config = data.settings
        previous = ScheduleSettings.model_validate(row.settings)
        if row.revision != data.revision:
            raise missions.MissionConflict("Schedule changed. Reload /autonomy before editing.")
        if previous == config:
            return _view(session, row)
        # Pausing preserves the cursor. Disabling or replacing the template retires old work.
        if previous.model_dump(exclude={"paused"}) != config.model_dump(exclude={"paused"}):
            active = repo.latest(session, active=True)
            if active:
                missions.cancel(session, active, "schedule_changed")
            row.next_run_at = surrounding(config, repo.now(session))[1] if config.enabled else None
        row.revision += 1
        row.settings = config.model_dump(mode="json")
        session.flush()
        return _view(session, row)


def tick(
    session: Session, client: TmdbClient, settings: Settings | None = None
) -> MissionView | None:
    """Run at most one due slot or one retry. Never hold the schedule lock during HTTP."""
    with session.begin():
        row = repo.settings(session, lock=True)
        config = ScheduleSettings.model_validate(row.settings)
        if not config.enabled or config.paused:
            return None
        active = repo.latest(session, active=True)
        now = repo.now(session)
        if active and active.status == "running" and active.deadline >= now:
            return None
        if row.next_run_at is not None and now >= row.next_run_at:
            slot, row.next_run_at = surrounding(config, now)
            if active:
                missions.cancel(session, active, "superseded")
            latest = repo.latest(session)
            if latest and latest.scheduled_for >= slot:
                return None
            spec = MissionCreate(**config.mission.model_dump())
            mission, _ = missions.create(session, spec, mission_graph.VERSION, scheduled_for=slot)
        elif active:
            mission = active
            if not missions.claim(session, mission, mission_graph.VERSION):
                return mission_service.view(mission)
            spec = MissionCreate(id=mission.id, **mission.spec)
        else:
            return None
        attempt = mission.attempts
        fresh = mission.catalogue_calls == 0
    return mission_service.execute_claim(
        session, spec, client, attempt, fresh=fresh, settings=settings
    )


def latest(session: Session) -> MissionView | None:
    row = repo.latest(session, published=True)
    return mission_service.view(row) if row else None


def record(session: Session, key: UUID, event: Event) -> EventReceipt:
    with session.begin():
        row = missions.get(session, key)
        if row.status != "completed" or event.tmdb_id not in {
            card["tmdb_id"] for card in row.report["results"]
        }:
            raise missions.MissionConflict("Film must belong to this published shortlist")
        saved = repo.record(session, key, event)
        if saved.position != event.position:
            raise missions.MissionConflict("First display position already recorded")
        if saved.reason != event.reason:
            raise missions.MissionConflict("Dismissal reason already recorded")
        return EventReceipt(mission_id=key, recorded_at=saved.recorded_at, **event.model_dump())


def daily(session: Session, day: date | None) -> DailyActivity:
    zone = ScheduleSettings.model_validate(repo.settings(session).settings).timezone
    day = day or repo.now(session).astimezone(ZoneInfo(zone)).date()
    start, end = bounds(day, zone)
    result = DailyActivity(day=day, timezone=zone, **repo.counts(session, start, end))
    films = set()
    for row in repo.runs(session, start, end):
        if row.scheduled_for is None:
            result.manual += 1
        else:
            result.scheduled += 1
        result.statuses[row.status] = result.statuses.get(row.status, 0) + 1
        result.attempts += row.attempts
        result.catalogue_calls += row.catalogue_calls
        agents = {step["node"] for step in row.report.get("trace", []) if step["node"] in REGISTRY}
        for agent in agents:
            result.agent_runs[agent] = result.agent_runs.get(agent, 0) + 1
        cards = row.report.get("results", [])
        result.published_cards += len(cards)
        films.update(card["tmdb_id"] for card in cards)
    result.distinct_films = len(films)
    return result
