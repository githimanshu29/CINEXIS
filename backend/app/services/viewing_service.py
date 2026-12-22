from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.viewing_model import Answer, Viewing
from app.repositories import diary_repository, movie_repository, profile_repository
from app.repositories import viewing_repository as repository
from app.schemas.viewing_schema import (
    AnswerInput,
    LearningSignal,
    PreferenceSummary,
    Status,
    ViewingCreate,
    ViewingEdit,
    ViewingResponse,
    ViewingSummary,
)
from app.services import movie_service, profile_service
from app.services.check_in import InvalidAnswer, questions, suggest_question, validate_answer
from app.services.tmdb import TmdbClient


class ViewingNotFound(Exception):
    pass


class ViewingConflict(Exception):
    pass


class IncompatibleAnswers(ViewingConflict):
    def __init__(self, questions: list[str], profile_version: int):
        self.questions = questions
        self.profile_version = profile_version
        super().__init__("Review answers before changing the viewing status")


def _load(session: Session, viewing_id: UUID, *, lock: bool = False) -> Viewing:
    viewing = repository.find(session, viewing_id, lock=lock)
    if viewing is None:
        raise ViewingNotFound
    return viewing


def _response(session: Session, viewing: Viewing) -> ViewingResponse:
    state = profile_repository.state(session, write=False)
    answers = repository.answers(session, viewing.id)
    answered = {answer.question_id: answer.choices for answer in answers}
    profile = profile_service.snapshot(session, state)
    available = [] if viewing.check_in_dismissed else questions(viewing.status)
    learning = [
        LearningSignal(
            question_id=evidence.question_id,
            dimension=dimension.value,
            direction=evidence.direction,
            reason=evidence.reason,
            current_preference=preference.preferred,
            status=preference.status,
            has_contradiction=preference.has_contradiction,
        )
        for dimension, preference in profile.preferences.items()
        for evidence in preference.evidence
        if evidence.viewing_id == viewing.id
    ]
    return ViewingResponse(
        **ViewingSummary.model_validate(viewing).model_dump(),
        profile_version=state.version,
        learning=learning,
        answers=answers,
        suggested_question_id=None
        if viewing.check_in_dismissed
        else suggest_question(
            viewing.status, answered, {d: p.status for d, p in profile.preferences.items()}
        ),
        preference_summary={
            dim.value: PreferenceSummary.model_validate(p, from_attributes=True)
            for dim, p in profile.preferences.items()
        },
        remaining_questions=[q for q in available if q.id not in answered],
        answered_questions=[q for q in available if q.id in answered],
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


def edit(session: Session, viewing_id: UUID, data: ViewingEdit) -> ViewingResponse:
    changes = data.model_dump(
        exclude_unset=True, exclude={"revision", "discard_incompatible_at_version"}
    )
    with session.begin():
        state = profile_repository.state(session, write=True)
        viewing = _load(session, viewing_id, lock=True)
        changed = {k: v for k, v in changes.items() if getattr(viewing, k) != v}
        if not changed:
            return _response(session, viewing)
        if viewing.revision != data.revision:
            raise ViewingConflict("Viewing changed. Reload before editing.")
        if changed.get("watched_at"):
            note = diary_repository.linked(session, viewing_id)
            if (
                note
                and changed["watched_at"]
                < diary_repository.shown(session, note.mission_id, note.tmdb_id).recorded_at
            ):
                raise ViewingConflict(
                    "Detach the diary link before moving the watch before its display"
                )
        if "status" in changed:
            invalid = []
            for existing in repository.answers(session, viewing_id):
                answer = AnswerInput.model_validate(existing, from_attributes=True)
                try:
                    validate_answer(changed["status"], existing.question_id, answer)
                except InvalidAnswer:
                    invalid.append(existing)
            if invalid:
                if data.discard_incompatible_at_version != state.version:
                    raise IncompatibleAnswers([a.question_id for a in invalid], state.version)
                for existing in invalid:
                    session.delete(existing)
                state.version += 1
        for name, value in changed.items():
            setattr(viewing, name, value)
        if changed.keys() & {"rating", "watched_at", "status"}:
            viewing.outcome_updated_at = func.clock_timestamp()
        viewing.revision += 1
        session.flush()
        return _response(session, viewing)


def history(
    session: Session,
    tmdb_id: int | None,
    limit: int,
    offset: int,
    status: Status | None = None,
    title: str | None = None,
) -> list[ViewingSummary]:
    rows = repository.history(session, tmdb_id, limit, offset, status, title)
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
        elif AnswerInput.model_validate(existing, from_attributes=True) != answer:
            state.version += 1
            existing.choices = answer.choices
            existing.impact = answer.impact
            existing.minute = answer.minute
            existing.scene_cue = answer.scene_cue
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
