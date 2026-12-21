from uuid import UUID

from fastapi import HTTPException

from app.config.database import DatabaseSession
from app.schemas.mission_schema import MissionCreate, MissionPreview, MissionView
from app.services import mission_service
from app.services.check_in import InvalidAnswer
from app.services.tmdb import Catalogue


def preview(data: MissionPreview) -> MissionView:
    """Exercise the workflow with fictional films, temporary history and no network."""
    try:
        return mission_service.preview(data)
    except InvalidAnswer as exc:
        raise HTTPException(422, str(exc)) from exc


def create(data: MissionCreate, session: DatabaseSession, catalogue: Catalogue) -> MissionView:
    """Run a TMDB discovery mission. Reuse the same request ID on retries."""
    return mission_service.start(session, data, catalogue)


def get(mission_id: UUID, session: DatabaseSession) -> MissionView:
    return mission_service.read(session, mission_id)


def resume(mission_id: UUID, session: DatabaseSession, catalogue: Catalogue) -> MissionView:
    """Resume a paused, interrupted or expired run using its durable checkpoint."""
    return mission_service.resume(session, mission_id, catalogue)


def cancel(mission_id: UUID, session: DatabaseSession) -> MissionView:
    return mission_service.cancel(session, mission_id)
