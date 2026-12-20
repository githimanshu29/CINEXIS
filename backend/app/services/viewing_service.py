from uuid import UUID

from sqlalchemy.orm import Session

from app.models.viewing_model import Answer, Viewing
from app.repositories import viewing_repository as repository
from app.schemas.viewing_schema import AnswerInput, ViewingCreate, ViewingResponse
from app.services.check_in import questions, suggest_question, validate_answer


class ViewingNotFound(Exception):
    pass


class ViewingConflict(Exception):
    pass


def _load(session: Session, viewing_id: UUID, *, lock: bool = False) -> Viewing:
    viewing = repository.find(session, viewing_id, lock=lock)
    if viewing is None:
        raise ViewingNotFound
    return viewing


def _response(session: Session, viewing: Viewing) -> ViewingResponse:
    answers = repository.answers(session, viewing.id)
    answered = {answer.question_id: answer.choices for answer in answers}
    return ViewingResponse(
        id=viewing.id,
        title=viewing.title,
        status=viewing.status,
        rating=viewing.rating,
        watched_at=viewing.watched_at,
        recorded_at=viewing.recorded_at,
        answers=answers,
        suggested_question_id=suggest_question(viewing.status, answered),
        remaining_questions=[q for q in questions(viewing.status) if q.id not in answered],
    )


def log_viewing(session: Session, data: ViewingCreate) -> ViewingResponse:
    with session.begin():
        repository.insert_once(session, data)
        viewing = _load(session, data.id)
        if any(getattr(viewing, key) != value for key, value in data.model_dump().items()):
            raise ViewingConflict
        return _response(session, viewing)


def read_viewing(session: Session, viewing_id: UUID) -> ViewingResponse:
    return _response(session, _load(session, viewing_id))


def save_answer(
    session: Session, viewing_id: UUID, question_id: str, data: AnswerInput
) -> ViewingResponse:
    with session.begin():
        # Serialize writers per viewing, including concurrent first submissions.
        viewing = _load(session, viewing_id, lock=True)
        answer = validate_answer(viewing.status, question_id, data)
        existing = session.get(Answer, (viewing_id, question_id))
        if existing is None:
            session.add(
                Answer(viewing_id=viewing_id, question_id=question_id, **answer.model_dump())
            )
        elif existing.choices != answer.choices or existing.impact != answer.impact:
            existing.choices = answer.choices
            existing.impact = answer.impact
            existing.revision += 1
        session.flush()
        return _response(session, viewing)
