from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.viewing_model import Answer, Viewing
from app.schemas.viewing_schema import ViewingCreate


def insert_once(session: Session, data: ViewingCreate, title: str) -> None:
    stmt = (
        insert(Viewing)
        # A transaction can start before a concurrent forecast and wait for its lock.
        # Timestamp the actual insert so a late rating cannot enter an earlier fold.
        .values(
            **data.model_dump(exclude={"title"}), title=title, recorded_at=func.clock_timestamp()
        )
        .on_conflict_do_nothing(index_elements=["id"])
    )
    session.execute(stmt)


def find(session: Session, viewing_id: UUID, *, lock: bool = False) -> Viewing | None:
    return session.get(Viewing, viewing_id, with_for_update=lock)


def history(session: Session, tmdb_id: int | None, limit: int, offset: int) -> list[Viewing]:
    query = select(Viewing).order_by(Viewing.recorded_at.desc(), Viewing.id.desc())
    if tmdb_id is not None:
        query = query.where(Viewing.tmdb_id == tmdb_id)
    return list(session.scalars(query.offset(offset).limit(limit)))


def answers(session: Session, viewing_id: UUID) -> list[Answer]:
    query = select(Answer).where(Answer.viewing_id == viewing_id).order_by(Answer.question_id)
    return list(session.scalars(query))
