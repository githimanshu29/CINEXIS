from fastapi import HTTPException

from app.config.database import DatabaseSession
from app.intelligence.baselines import evaluate
from app.schemas.evaluation_schema import Report, Retrospective
from app.schemas.movie_schema import TmdbId
from app.schemas.ridge_schema import RidgePreview, RidgeReport
from app.schemas.scoring_schema import FilmInput, Pool, PredictionView, PreviewPool, Shortlist
from app.schemas.viewing_schema import ExpectedVersion
from app.services import prediction_service as service
from app.services.check_in import InvalidAnswer
from app.services.tmdb import Catalogue


def preview_shortlist(data: PreviewPool) -> Shortlist:
    """Try fictional observations and check-ins offline. IDs are supplied by the caller."""
    try:
        return service.preview(data)
    except InvalidAnswer as exc:
        raise HTTPException(422, str(exc)) from exc


def shortlist(data: Pool, session: DatabaseSession) -> Shortlist:
    """Score supplied IDs locally using saved preferences. No verification or writes."""
    return service.shortlist(session, data)


def freeze_prediction(
    tmdb_id: TmdbId,
    data: FilmInput,
    session: DatabaseSession,
    catalogue: Catalogue,
    expected_version: ExpectedVersion = None,
) -> PredictionView:
    """Verify identity and freeze the first estimate before logging this movie."""
    try:
        return service.freeze(session, tmdb_id, data, catalogue, expected_version)
    except service.PredictionConflict as exc:
        raise HTTPException(409, str(exc)) from exc


def get_prediction(tmdb_id: TmdbId, session: DatabaseSession) -> PredictionView:
    """Read the original aggregate even after the current profile changes."""
    result = service.read_prediction(session, tmdb_id)
    if result is None:
        raise HTTPException(404, "Prediction not found")
    return result


def preview_audience(data: Retrospective) -> Report:
    """Leave one film out at a time using only the supplied first-watch rows."""
    return evaluate(data.rows, prospective=False)


def audience(session: DatabaseSession) -> Report:
    """Evaluate frozen audience scores using labels available at each prediction time."""
    return service.audience_report(session)


def preview_ridge(data: RidgePreview) -> RidgeReport:
    """Rebuild each profile without the test film. Retrospective and read-only."""
    try:
        return service.ridge_preview(data)
    except InvalidAnswer as exc:
        raise HTTPException(422, str(exc)) from exc


def ridge(session: DatabaseSession) -> RidgeReport:
    """Replay frozen pre-watch inputs and prior recorded outcomes only."""
    return service.ridge_report(session)
