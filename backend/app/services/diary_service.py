"""Join a historical recommendation to explicitly reported events and a chosen watch."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.models.diary_model import DiscoveryNote
from app.models.prediction_model import Prediction
from app.models.viewing_model import Viewing
from app.repositories import diary_repository as repo
from app.repositories import mission_repository as missions
from app.repositories import viewing_repository
from app.schemas.diary_schema import Diary, DiaryEntry, DiaryUpdate, NoteFields
from app.schemas.schedule_schema import EventReceipt
from app.schemas.scoring_schema import PredictionView
from app.schemas.viewing_schema import ViewingSummary


def _published(session, key, *, lock=False):
    mission = missions.get(session, key, lock=lock)
    if mission.status != "completed":
        raise missions.MissionConflict("Mission has no published results")
    return mission


def read(session: Session, key: UUID) -> Diary:
    mission = _published(session, key)
    events = repo.events(session, key)
    entries = []
    for rank, card in enumerate(mission.report["results"], 1):
        film = card["tmdb_id"]
        note = session.get(DiscoveryNote, (key, film))
        fields = NoteFields.model_validate(note, from_attributes=True) if note else NoteFields()
        viewing = session.get(Viewing, fields.viewing_id) if fields.viewing_id else None
        prediction = session.get(Prediction, film)
        first = None
        if prediction and prediction.predicted_at <= mission.completed_at:
            first = PredictionView.model_validate(prediction)
        entries.append(
            DiaryEntry(
                **fields.model_dump(),
                tmdb_id=film,
                title=card["title"],
                rank=rank,
                fit=card["fit"],
                coverage=card["coverage"],
                first_prediction=first,
                events=[
                    EventReceipt.model_validate(e, from_attributes=True)
                    for e in events
                    if e.tmdb_id == film
                ],
                viewing=ViewingSummary.model_validate(viewing) if viewing else None,
                revision=note.revision if note else 0,
                updated_at=note.updated_at if note else None,
            )
        )
    return Diary(mission_id=key, published_at=mission.completed_at, entries=entries)


def replace(session: Session, key: UUID, film: int, data: DiaryUpdate) -> Diary:
    with session.begin():
        mission = _published(session, key, lock=True)
        if film not in {r["tmdb_id"] for r in mission.report["results"]}:
            raise missions.MissionConflict("Movie is not on this shortlist")
        shown = repo.shown(session, key, film)
        if not shown:
            raise missions.MissionConflict("Record actual display before attaching a diary entry")
        note = session.get(DiscoveryNote, (key, film))
        fields = data.model_dump(exclude={"revision"})
        if note and all(getattr(note, k) == v for k, v in fields.items()):
            return read(session, key)
        if data.revision != (note.revision if note else 0):
            raise missions.MissionConflict("Diary entry changed. Reload before replacing it.")
        if data.viewing_id:
            # Lock the watch before checking attribution, including across different missions.
            viewing = viewing_repository.find(session, data.viewing_id, lock=True)
            if not viewing or viewing.tmdb_id != film:
                raise missions.MissionConflict("Link a viewing of this exact movie")
            if viewing.recorded_at < shown.recorded_at or (
                viewing.watched_at and viewing.watched_at < shown.recorded_at
            ):
                raise missions.MissionConflict("Viewing predates the reported display")
            other = repo.linked(session, data.viewing_id)
            if other and other.mission_id != key:
                raise missions.MissionConflict("Viewing already attributed to another mission")
        if note:
            for name, value in fields.items():
                setattr(note, name, value)
            note.revision += 1
        else:
            session.add(DiscoveryNote(mission_id=key, tmdb_id=film, **fields))
        session.flush()
        return read(session, key)
