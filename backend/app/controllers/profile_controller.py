from fastapi import HTTPException

from app.config.database import DatabaseSession
from app.schemas.profile_schema import (
    Dimension,
    PreferenceEdit,
    PreviewRequest,
    ProfileDetail,
    TasteProfile,
)
from app.schemas.viewing_schema import ExpectedVersion
from app.services import profile_service
from app.services.check_in import InvalidAnswer


def get_profile(session: DatabaseSession) -> ProfileDetail:
    """Rebuild the current profile from retained answers and explicit corrections."""
    return profile_service.read_profile(session)


def preview_profile(data: PreviewRequest) -> TasteProfile:
    """Try sample check-ins in memory. No database, logging of answers or model calls."""
    try:
        return profile_service.preview(data)
    except InvalidAnswer as exc:
        raise HTTPException(422, str(exc)) from exc


def correct_preference(
    dimension: Dimension,
    data: PreferenceEdit,
    session: DatabaseSession,
    expected_version: ExpectedVersion = None,
) -> ProfileDetail:
    """An explicit preference takes priority. Set choice to null to clear that override."""
    try:
        return profile_service.correct_preference(session, dimension, data.choice, expected_version)
    except InvalidAnswer as exc:
        raise HTTPException(422, str(exc)) from exc


def forget_preference(
    dimension: Dimension,
    session: DatabaseSession,
    expected_version: ExpectedVersion = None,
) -> ProfileDetail:
    """Remove the correction and ignore prior contributions. Original diary answers remain."""
    return profile_service.forget_preference(session, dimension, expected_version)
