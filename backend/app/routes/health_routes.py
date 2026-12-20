from fastapi import APIRouter
from sqlalchemy import select

from app.config.database import DatabaseSession
from app.models.viewing_model import Answer, Viewing

router = APIRouter(tags=["Health"])


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness. This works even before PostgreSQL is configured."""
    return {"status": "ok"}


@router.get("/ready")
def ready(session: DatabaseSession) -> dict[str, str]:
    """Check connectivity and that both tables have the required columns."""
    session.execute(select(Viewing, Answer).outerjoin(Answer).limit(0))
    return {"status": "ready"}
