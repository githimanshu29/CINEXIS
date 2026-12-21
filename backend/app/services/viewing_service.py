from uuid import UUID

from sqlalchemy.orm import Session

from app.models.viewing_model import Answer, Viewing
from app.repositories import movie_repository, profile_repository
from app.repositories import viewing_repository as repository
from app.schemas.viewing_schema import AnswerInput, ViewingCreate, ViewingResponse, ViewingSummary
from app.services import movie_service
from app.services.check_in import questions, suggest_question, validate_answer
from app.services.tmdb import TmdbClient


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
        **ViewingSummary.model_validate(viewing).model_dump(),
        answers=answers,
        suggested_question_id=suggest_question(viewing.status, answered),
        remaining_questions=[q for q in questions(viewing.status) if q.id not in answered],
    )


def log_viewing(session: Session, data: ViewingCreate, catalogue: TmdbClient) -> ViewingResponse:
    title = data.title
    resolved = None
    if data.tmdb_id is not None:
        # Release the DB connection before contacting TMDB. Rewatches work offline.
        with session.begin():
            previous = repository.find(session, data.id)
            if previous is not None and previous.tmdb_id != data.tmdb_id:
                raise ViewingConflict
            title = movie_repository.saved_title(session, data.tmdb_id)
        if title is None:
            resolved = movie_service.details(catalogue, data.tmdb_id)
    with session.begin():
        if data.tmdb_id is not None:
            # Linked watches and first predictions share one ordering point.
            profile_repository.state(session, write=True)
        if resolved is not None:
            title = movie_repository.save_once(session, resolved)
        assert title is not None  # ViewingCreate requires a title or an ID.
        repository.insert_once(session, data, title)
        viewing = _load(session, data.id)
        expected = data.model_dump() | {"title": title}
        if any(getattr(viewing, key) != value for key, value in expected.items()):
            raise ViewingConflict
        return _response(session, viewing)


def history(session: Session, tmdb_id: int | None, limit: int, offset: int) -> list[ViewingSummary]:
    rows = repository.history(session, tmdb_id, limit, offset)
    return [ViewingSummary.model_validate(row) for row in rows]


def read_viewing(session: Session, viewing_id: UUID) -> ViewingResponse:
    return _response(session, _load(session, viewing_id))


def save_answer(
    session: Session,
    viewing_id: UUID,
    question_id: str,
    data: AnswerInput,
    expected_version: int | None = None,
) -> ViewingResponse:
    with session.begin():
        state = profile_repository.state(session, write=True, expected_version=expected_version)
        viewing = _load(session, viewing_id, lock=True)
        answer = validate_answer(viewing.status, question_id, data)
        existing = session.get(Answer, (viewing_id, question_id))
        if existing is None:
            state.version += 1
            session.add(
                Answer(
                    viewing_id=viewing_id,
                    question_id=question_id,
                    created_version=state.version,
                    **answer.model_dump(),
                )
            )
        elif existing.choices != answer.choices or existing.impact != answer.impact:
            state.version += 1
            existing.choices = answer.choices
            existing.impact = answer.impact
            existing.revision += 1
        session.flush()
        return _response(session, viewing)


def delete_answer(
    session: Session, viewing_id: UUID, question_id: str, expected_version: int | None
) -> ViewingResponse:
    with session.begin():
        state = profile_repository.state(session, write=True, expected_version=expected_version)
        viewing = _load(session, viewing_id, lock=True)
        answer = session.get(Answer, (viewing_id, question_id))
        if answer is not None:
            session.delete(answer)
            state.version += 1
            session.flush()
        return _response(session, viewing)
