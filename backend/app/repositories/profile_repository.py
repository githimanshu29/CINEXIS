from collections.abc import Iterator

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.profile_model import ProfileState
from app.models.viewing_model import Answer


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
