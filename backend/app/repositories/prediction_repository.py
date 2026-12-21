from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.prediction_model import Prediction
from app.models.viewing_model import Viewing
from app.schemas.ridge_schema import FrozenOutcome


def logged_ids(session: Session, ids: set[int]) -> set[int]:
    return set(session.scalars(select(Viewing.tmdb_id).where(Viewing.tmdb_id.in_(ids)).distinct()))


def outcomes(session: Session) -> list[FrozenOutcome]:
    # Use the first log even if incomplete. A later rewatch cannot replace a missing outcome.
    first = (
        select(Viewing.id)
        .where(Viewing.tmdb_id == Prediction.tmdb_id)
        .order_by(Viewing.recorded_at, Viewing.id)
        .limit(1)
        .correlate(Prediction)
        .scalar_subquery()
    )
    query = select(
        Prediction.tmdb_id,
        Prediction.predicted_at,
        Prediction.audience,
        Prediction.fit,
        Prediction.coverage,
        Prediction.rules_version,
        Prediction.scorer_version,
        Viewing.rating,
        Viewing.status,
        Viewing.watched_at,
        Viewing.recorded_at,
        Viewing.outcome_updated_at,
    ).outerjoin(Viewing, Viewing.id == first)
    return [FrozenOutcome.model_validate(row) for row in session.execute(query).mappings()]
