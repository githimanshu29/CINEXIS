from collections.abc import Iterator
from uuid import UUID

from sqlalchemy.orm import Session

from app.memory.dimensions import DIMENSIONS
from app.memory.profile import build_profile, extract
from app.models.profile_model import ProfileState
from app.repositories import profile_repository as repository
from app.schemas.profile_schema import (
    Dimension,
    Evidence,
    PreviewRequest,
    ProfileDetail,
    TasteProfile,
)
from app.schemas.viewing_schema import AnswerInput
from app.services.check_in import InvalidAnswer, validate_answer


def _observations(session: Session, state: ProfileState) -> Iterator[tuple[Dimension, Evidence]]:
    for row in repository.answers(session):
        signals = extract(
            row.viewing_id,
            row.question_id,
            AnswerInput(choices=row.choices, impact=row.impact),
            revision=row.revision,
            updated_at=row.updated_at,
        )
        for dim, evidence in signals:
            if row.created_version > state.forgotten_through.get(dim, -1):
                yield dim, evidence


def snapshot(session: Session, state: ProfileState) -> TasteProfile:
    """Rebuild inside the caller's transaction while it holds the profile lock."""
    return build_profile(_observations(session, state), state.overrides, state.version)


def _detail(session: Session, state: ProfileState, profile: TasteProfile) -> ProfileDetail:
    # Resolve only retained sources, within the same profile lock as the snapshot.
    ids = {e.viewing_id for p in profile.preferences.values() for e in p.evidence}
    return ProfileDetail(
        version=state.version,
        rules_version=profile.rules_version,
        preferences=profile.preferences,
        sources=repository.sources(session, ids),
        forgotten_through=state.forgotten_through,
    )


def read_profile(session: Session) -> ProfileDetail:
    with session.begin():
        state = repository.state(session, write=False)
        return _detail(session, state, snapshot(session, state))


def preview(data: PreviewRequest) -> TasteProfile:
    # Stable sample IDs let the caller trace each reason to an input, without persistence.
    observations = []
    for index, viewing in enumerate(data.viewings, start=1):
        for question_id, raw in viewing.answers.items():
            answer = validate_answer(viewing.status, question_id, raw)
            observations.extend(
                extract(UUID(int=index), question_id, answer, revision=1, updated_at=None)
            )
    return build_profile(observations, {}, version=None)


def correct_preference(
    session: Session, dim: Dimension, choice: str | None, expected_version: int | None
) -> ProfileDetail:
    if choice is not None and choice not in DIMENSIONS[dim][1]:
        raise InvalidAnswer("Choose an option from this dimension or null to remove the correction")
    with session.begin():
        state = repository.state(session, write=True, expected_version=expected_version)
        if state.overrides.get(dim) != choice:
            changed = dict(state.overrides)
            if choice is None:
                changed.pop(dim)
            else:
                changed[dim] = choice
            state.overrides = changed
            state.version += 1
        return _detail(session, state, snapshot(session, state))


def forget_preference(
    session: Session, dim: Dimension, expected_version: int | None
) -> ProfileDetail:
    with session.begin():
        state = repository.state(session, write=True, expected_version=expected_version)
        current = snapshot(session, state)
        if dim not in state.overrides and not current.preferences[dim].evidence:
            return _detail(session, state, current)
        state.overrides = {k: v for k, v in state.overrides.items() if k != dim}
        # Leave the viewing diary intact. Editing an old multi-choice answer must
        # never reintroduce the ignored signals. Only newly created answers count.
        state.forgotten_through = {**state.forgotten_through, dim.value: state.version}
        state.version += 1
        return _detail(session, state, snapshot(session, state))
