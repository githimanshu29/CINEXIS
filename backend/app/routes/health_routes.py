from fastapi import APIRouter
from sqlalchemy import select

from app.config.database import DatabaseSession
from app.models.movie_model import Movie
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
    return {"status": "ready"}
