from uuid import UUID

from fastapi import HTTPException

from app.config.database import DatabaseSession
from app.schemas.viewing_schema import AnswerInput, ViewingCreate, ViewingResponse
from app.services import viewing_service
from app.services.check_in import InvalidAnswer


def create_viewing(data: ViewingCreate, session: DatabaseSession) -> ViewingResponse:
    try:
        return viewing_service.log_viewing(session, data)
    except viewing_service.ViewingConflict as exc:
        raise HTTPException(409, "Viewing ID already belongs to a different submission") from exc


def get_viewing(viewing_id: UUID, session: DatabaseSession) -> ViewingResponse:
    try:
        return viewing_service.read_viewing(session, viewing_id)
    except viewing_service.ViewingNotFound as exc:
        raise HTTPException(404, "Viewing not found") from exc


def put_answer(
    viewing_id: UUID, question_id: str, data: AnswerInput, session: DatabaseSession
) -> ViewingResponse:
    try:
        return viewing_service.save_answer(session, viewing_id, question_id, data)
    except viewing_service.ViewingNotFound as exc:
        raise HTTPException(404, "Viewing not found") from exc
    except InvalidAnswer as exc:
        raise HTTPException(422, str(exc)) from exc
