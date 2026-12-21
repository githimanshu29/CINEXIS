from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.config.database import DatabaseSession
from app.models.diary_model import DiscoveryNote
from app.models.gateway_model import Attempt
from app.models.mission_model import Mission
from app.models.movie_model import Movie
from app.models.prediction_model import Prediction
from app.models.profile_model import ProfileState
from app.models.schedule_model import RecommendationEvent, Schedule
from app.models.viewing_model import Answer, Viewing

router = APIRouter(tags=["Health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness. This works even before PostgreSQL is configured."""
    return {"status": "ok"}


@router.get("/ready")
def ready(session: DatabaseSession) -> dict[str, str]:
    """Check required tables independently of the external movie catalogue."""
    session.execute(
        select(Viewing, Answer, Movie)
        .select_from(Viewing)
        .outerjoin(Answer)
        .outerjoin(Movie)
        .limit(0)
    )
    session.execute(select(Prediction).limit(0))
    session.execute(select(Attempt).limit(0))
    session.execute(select(Mission).limit(0))
    session.execute(select(Schedule).limit(0))
    session.execute(select(RecommendationEvent).limit(0))
    session.execute(select(DiscoveryNote).limit(0))
    if session.get(ProfileState, 1) is None:
        raise HTTPException(503, "Missing profile state")
    return {"status": "ready"}
