from uuid import UUID

from fastapi import HTTPException, Query, Request

from app.config.database import DatabaseSession
from app.schemas.gateway_schema import BriefOption
from app.schemas.mission_schema import (
    Discovery,
    MissionCreate,
    MissionPreview,
    MissionView,
    Replacement,
    RunSummary,
    SavedCard,
    Status,
)
from app.services import gateway_service, mission_service
from app.services.check_in import InvalidAnswer
from app.services.tmdb import Catalogue


def briefs() -> list[BriefOption]:
    """List fictional discovery briefs and the two permitted strategies for each."""
    return list(gateway_service.DISCOVERY.values())


def preview(data: MissionPreview) -> MissionView:
    """Exercise the workflow with fictional films, temporary history and no network."""
    try:
        return mission_service.preview(data)
    except InvalidAnswer as exc:
        raise HTTPException(422, str(exc)) from exc


def create(
    data: MissionCreate, session: DatabaseSession, catalogue: Catalogue, request: Request
) -> MissionView:
    """Run a TMDB discovery mission. Reuse the same request ID on retries."""
    return mission_service.start(session, data, catalogue, request.app.state.settings)


def get(mission_id: UUID, session: DatabaseSession) -> MissionView:
    return mission_service.read(session, mission_id)


def discover(session: DatabaseSession) -> Discovery:
    """Latest published shortlists, with swaps and current visibility applied."""
    return mission_service.discover(session)


def history(
    session: DatabaseSession,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=1000000),
    status: Status | None = None,
    scheduled: bool | None = None,
) -> list[RunSummary]:
    """Newest runs first. Filter by status and manual or scheduled trigger."""
    return mission_service.history(session, limit, offset, status, scheduled)


def saved(
    session: DatabaseSession,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=1000000),
) -> list[SavedCard]:
    """Return the most recently saved card for each film, including previously watched films."""
    return mission_service.saved(session, limit, offset)


def replacement(
    mission_id: UUID, data: Replacement, session: DatabaseSession, catalogue: Catalogue
) -> MissionView:
    """Find one alternative using the same strategy, excluding the source cards. No new inference."""
    return mission_service.replacement(
        session, mission_id, data.id, catalogue, data.replace_tmdb_id
    )


def resume(
    mission_id: UUID, session: DatabaseSession, catalogue: Catalogue, request: Request
) -> MissionView:
    """Resume a paused, interrupted or expired run using its durable checkpoint."""
    return mission_service.resume(session, mission_id, catalogue, request.app.state.settings)


def cancel(mission_id: UUID, session: DatabaseSession) -> MissionView:
    return mission_service.cancel(session, mission_id)
