from typing import Annotated
from uuid import UUID

from fastapi import HTTPException, Query

from app.config.database import DatabaseSession
from app.schemas.movie_schema import TmdbId
from app.schemas.viewing_schema import (
    AnswerInput,
    ExpectedVersion,
    Status,
    ViewingCreate,
    ViewingEdit,
    ViewingResponse,
    ViewingSummary,
)
from app.services import viewing_service
from app.services.check_in import InvalidAnswer
from app.services.tmdb import Catalogue


def create_viewing(
    data: ViewingCreate, session: DatabaseSession, catalogue: Catalogue
) -> ViewingResponse:
    """Use a TMDB search result's ID, or supply just a title for manual logging."""
    try:
        return viewing_service.log_viewing(session, data, catalogue)
    except viewing_service.ViewingConflict as exc:
        raise HTTPException(409, "Viewing ID already belongs to a different submission") from exc


def edit_viewing(viewing_id: UUID, data: ViewingEdit, session: DatabaseSession) -> ViewingResponse:
    """Correct an existing watch. Omitted fields stay unchanged. A replay requires a new ID."""
    try:
        return viewing_service.edit(session, viewing_id, data)
    except viewing_service.ViewingNotFound as exc:
        raise HTTPException(404, "Viewing not found") from exc
    except viewing_service.IncompatibleAnswers as exc:
        raise HTTPException(
            409,
            {
                "code": "incompatible_answers",
                "questions": exc.questions,
                "profile_version": exc.profile_version,
            },
        ) from exc
    except viewing_service.ViewingConflict as exc:
        raise HTTPException(409, str(exc)) from exc


def list_viewings(
    session: DatabaseSession,
    tmdb_id: TmdbId | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    status: Status | None = None,
    title: Annotated[str | None, Query(min_length=1, max_length=250, pattern=r"^[^\x00]+$")] = None,
) -> list[ViewingSummary]:
    """Browse saved viewings, most recently recorded first. Filter by film for rewatches."""
    if title is not None and not title.strip():
        raise HTTPException(422, "Enter a title")
    return viewing_service.history(
        session, tmdb_id, limit, offset, status, title.strip() if title else None
    )


def get_viewing(viewing_id: UUID, session: DatabaseSession) -> ViewingResponse:
    try:
        return viewing_service.read_viewing(session, viewing_id)
    except viewing_service.ViewingNotFound as exc:
        raise HTTPException(404, "Viewing not found") from exc


def put_answer(
    viewing_id: UUID,
    question_id: str,
    data: AnswerInput,
    session: DatabaseSession,
    expected_version: ExpectedVersion = None,
) -> ViewingResponse:
    try:
        return viewing_service.save_answer(session, viewing_id, question_id, data, expected_version)
    except viewing_service.ViewingNotFound as exc:
        raise HTTPException(404, "Viewing not found") from exc
    except InvalidAnswer as exc:
        raise HTTPException(422, str(exc)) from exc


def delete_answer(
    viewing_id: UUID,
    question_id: str,
    session: DatabaseSession,
    expected_version: ExpectedVersion = None,
) -> ViewingResponse:
    """Erase one diary answer and its profile contribution. Keep the viewing."""
    try:
        return viewing_service.delete_answer(session, viewing_id, question_id, expected_version)
    except viewing_service.ViewingNotFound as exc:
        raise HTTPException(404, "Viewing not found") from exc
