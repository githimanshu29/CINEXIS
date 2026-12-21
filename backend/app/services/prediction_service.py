from sqlalchemy.orm import Session

from app.intelligence.baselines import evaluate
from app.intelligence.scoring import SCORER_VERSION, rank, score
from app.models.prediction_model import Prediction
from app.repositories import movie_repository, prediction_repository, profile_repository
from app.schemas.evaluation_schema import Report
from app.schemas.profile_schema import TasteProfile
from app.schemas.ridge_schema import RidgePreview, RidgeReport
from app.schemas.scoring_schema import (
    Candidate,
    FilmInput,
    Pool,
    PredictionView,
    PreviewPool,
    Shortlist,
)
from app.services import movie_service, profile_service
from app.services.tmdb import TmdbClient


class PredictionConflict(Exception):
    pass


def preview(data: PreviewPool) -> Shortlist:
    return rank(data, profile_service.preview(data.history), set(data.seen))


def shortlist(session: Session, data: Pool) -> Shortlist:
    with session.begin():
        state = profile_repository.state(session, write=False)
        profile = profile_service.snapshot(session, state)
        seen = prediction_repository.logged_ids(session, {film.tmdb_id for film in data.candidates})
    return rank(data, profile, seen)


def _existing(session: Session, tmdb_id: int, data: FilmInput) -> PredictionView | None:
    prior = session.get(Prediction, tmdb_id)
    if prior is not None:
        if (
            prior.features != data.model_dump(mode="json")["features"]
            or prior.audience != data.audience
        ):
            raise PredictionConflict("First prediction already exists with different inputs")
        return PredictionView.model_validate(prior)
    if prediction_repository.logged_ids(session, {tmdb_id}):
        raise PredictionConflict("Movie already logged")
    return None


def freeze(
    session: Session,
    tmdb_id: int,
    data: FilmInput,
    catalogue: TmdbClient,
    expected_version: int | None,
) -> PredictionView:
    with session.begin():
        if prior := _existing(session, tmdb_id, data):
            return prior
        if expected_version is not None:
            profile_repository.state(session, write=False, expected_version=expected_version)
        known = movie_repository.saved_title(session, tmdb_id)
    # No database connection or profile lock is held across a provider call.
    resolved = None if known else movie_service.details(catalogue, tmdb_id)
    with session.begin():
        state = profile_repository.state(session, write=True)
        if prior := _existing(session, tmdb_id, data):
            return prior
        if expected_version is not None and state.version != expected_version:
            raise profile_repository.StaleProfile
        profile = profile_service.snapshot(session, state)
        result = score(Candidate(tmdb_id=tmdb_id, **data.model_dump()), profile)
        if result.fit is None and result.audience is None:
            raise PredictionConflict("No personal fit or audience rating to freeze")
        if resolved:
            movie_repository.save_once(session, resolved)
        return _store(session, tmdb_id, data, profile, result.fit, result.coverage)


def _store(session, tmdb_id, data, profile, fit, coverage):
    record = Prediction(
        tmdb_id=tmdb_id,
        profile_version=profile.version,
        rules_version=profile.rules_version,
        scorer_version=SCORER_VERSION,
        features=data.model_dump(mode="json")["features"],
        audience=data.audience,
        fit=fit,
        coverage=coverage,
    )
    session.add(record)
    session.flush()
    return PredictionView.model_validate(record)


def freeze_shortlist(
    session: Session, cards: list[dict], observations: list[Candidate], profile: TasteProfile
):
    """Caller owns the publication transaction and exclusive profile lock."""
    notes = {item.tmdb_id: item for item in observations}
    for card in cards:
        key = card["tmdb_id"]
        candidate = notes.get(key)
        if candidate is None or session.get(Prediction, key) is not None:
            continue
        # Use the lasting profile only. The historical mission card keeps any temporary fit.
        comparison = score(candidate, profile)
        if comparison.fit is None and candidate.audience is None:
            continue
        movie_repository.save_identity(session, key, card["title"], card["year"])
        _store(session, key, candidate, profile, comparison.fit, comparison.coverage)


def read_prediction(session: Session, tmdb_id: int) -> PredictionView | None:
    record = session.get(Prediction, tmdb_id)
    return PredictionView.model_validate(record) if record else None


def audience_report(session: Session) -> Report:
    with session.begin():
        rows = prediction_repository.outcomes(session)
    return evaluate(rows, prospective=True)


def ridge_report(session: Session) -> RidgeReport:
    from app.intelligence.ridge import experiment

    with session.begin():
        rows = prediction_repository.outcomes(session)
    return experiment(rows, prospective=True)


def ridge_preview(data: RidgePreview) -> RidgeReport:
    from app.intelligence.ridge import experiment

    return experiment(data.rows, prospective=False)
