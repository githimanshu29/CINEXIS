"""Deterministic replay of current observations. No database or model calls."""

from collections.abc import Iterable, Iterator
from datetime import datetime
from uuid import UUID

from app.memory.dimensions import ASPECT_DIMENSIONS, DIMENSIONS
from app.schemas.profile_schema import Dimension, Evidence, Preference, TasteProfile
from app.schemas.viewing_schema import AnswerInput


def extract(
    viewing_id: UUID,
    question_id: str,
    answer: AnswerInput,
    *,
    revision: int,
    updated_at: datetime | None,
) -> Iterator[tuple[Dimension, Evidence]]:
    source = dict(
        viewing_id=viewing_id, question_id=question_id, revision=revision, updated_at=updated_at
    )
    choices = answer.choices
    if question_id in DIMENSIONS:
        dim = Dimension(question_id)
        choice = choices[0]
        if choice in DIMENSIONS[dim][1]:
            yield (
                dim,
                Evidence(
                    **source,
                    choice=choice,
                    direction="for",
                    reason="Chosen for similar films in this check-in",
                ),
            )
        elif choice == "depends":
            yield (
                dim,
                Evidence(**source, choice=None, direction="unclear", reason="Depends on the film"),
            )
    elif question_id in {"liked", "disliked"}:
        for aspect in choices:
            if aspect in ASPECT_DIMENSIONS:
                yield (
                    ASPECT_DIMENSIONS[aspect],
                    Evidence(
                        **source,
                        choice=None,
                        direction="unclear",
                        reason=f"{question_id.capitalize()} {aspect}, preferred level unspecified",
                    ),
                )
    elif question_id == "stopped_reason" and choices == ["too_slow"]:
        yield (
            Dimension.PACING,
            Evidence(
                **source,
                choice="slow",
                direction="against",
                reason="Stopped because the pace was too slow",
            ),
        )
    elif question_id == "ending" and "ambiguous" in choices:
        # Impact is for the whole answer. Do not attribute a joint reaction to one tag.
        if len(choices) == 1 and answer.impact in {"helped", "hurt"}:
            yield (
                Dimension.ENDING,
                Evidence(
                    **source,
                    choice="open",
                    direction="for" if answer.impact == "helped" else "against",
                    reason=f"Ambiguity {answer.impact} enjoyment",
                ),
            )
        else:
            yield (
                Dimension.ENDING,
                Evidence(
                    **source,
                    choice=None,
                    direction="unclear",
                    reason="Impact of ambiguity alone is unclear",
                ),
            )


def consolidate(dim: Dimension, evidence: list[Evidence], override: str | None) -> Preference:
    # A viewing can supply several clues. Count at most one vote per viewing per side.
    positive = {e.choice for e in evidence if e.direction == "for"}
    negative = {e.choice for e in evidence if e.direction == "against"}
    conflict = len(positive) > 1 or bool(positive & negative)
    preferred = override
    if override is not None:
        conflict = conflict or bool(positive - {override}) or override in negative
    elif len(positive) == 1 and not conflict:
        preferred = next(iter(positive))

    supporting = {e.viewing_id for e in evidence if e.direction == "for" and e.choice == preferred}
    opposing = {
        e.viewing_id
        for e in evidence
        if (e.direction == "against" and e.choice == preferred)
        or (e.direction == "for" and e.choice != preferred)
    }
    if override is not None:
        status = "explicit"
    elif conflict:
        status = "conflicted"
    elif preferred is None:
        status = "unknown"
    elif len(supporting) < 2:
        status = "provisional"
    else:
        status = "consistent"

    return Preference(
        choices=DIMENSIONS[dim][1],
        preferred=preferred,
        status=status,
        has_contradiction=conflict,
        evidence_count=len({e.viewing_id for e in evidence}),
        supporting_views=len(supporting),
        opposing_views=len(opposing) if preferred else 0,
        evidence=evidence,
    )


def build_profile(
    observations: Iterable[tuple[Dimension, Evidence]],
    overrides: dict[str, str],
    version: int | None,
) -> TasteProfile:
    grouped = {dim: [] for dim in Dimension}
    for dim, observation in observations:
        grouped[dim].append(observation)
    return TasteProfile(
        version=version,
        preferences={
            dim: consolidate(dim, rows, overrides.get(dim)) for dim, rows in grouped.items()
        },
    )
