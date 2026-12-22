from collections.abc import Iterator
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.profile_model import ProfileState
from app.models.viewing_model import Answer, Viewing
from app.schemas.profile_schema import EvidenceSource


class StaleProfile(Exception):
    pass


def state(session: Session, *, write: bool, expected_version: int | None = None) -> ProfileState:
    # FOR SHARE holds a stable version across the answer read. Every writer takes
    # FOR UPDATE first, including a correction to an existing answer.
    query = select(ProfileState).where(ProfileState.id == 1).with_for_update(read=not write)
    profile = session.scalars(query).one()
    if expected_version is not None and profile.version != expected_version:
        raise StaleProfile
    return profile


def answers(session: Session) -> Iterator[Answer]:
    query = select(Answer).order_by(Answer.updated_at.desc(), Answer.viewing_id, Answer.question_id)
    yield from session.scalars(query)


def sources(session: Session, ids: set[UUID]) -> dict[UUID, EvidenceSource]:
    if not ids:
        return {}
    query = select(
        Viewing.id, Viewing.title, Viewing.tmdb_id, Viewing.watched_at, Viewing.recorded_at
    ).where(Viewing.id.in_(ids))
    return {
        row.id: EvidenceSource.model_validate(row, from_attributes=True)
        for row in session.execute(query)
    }
