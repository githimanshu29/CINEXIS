from uuid import UUID

from app.config.database import DatabaseSession
from app.schemas.diary_schema import Diary, DiaryUpdate
from app.schemas.movie_schema import TmdbId
from app.services import diary_service


def read(mission_id: UUID, session: DatabaseSession) -> Diary:
    """Read published cards with display receipts, optional notes and explicitly linked watches."""
    return diary_service.read(session, mission_id)


def replace(
    mission_id: UUID, tmdb_id: TmdbId, data: DiaryUpdate, session: DatabaseSession
) -> Diary:
    """Replace a private note. Send only the current revision to clear it and detach the watch."""
    return diary_service.replace(session, mission_id, tmdb_id, data)
