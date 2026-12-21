from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.diary_model import DiscoveryNote
from app.models.schedule_model import RecommendationEvent


def linked(session: Session, viewing_id: UUID) -> DiscoveryNote | None:
    return session.scalar(select(DiscoveryNote).where(DiscoveryNote.viewing_id == viewing_id))


def events(session: Session, key: UUID):
    return session.scalars(
        select(RecommendationEvent)
        .where(RecommendationEvent.mission_id == key)
        .order_by(RecommendationEvent.recorded_at, RecommendationEvent.kind)
    ).all()


def shown(session: Session, key: UUID, film: int):
    return session.get(RecommendationEvent, (key, film, "shown"))
