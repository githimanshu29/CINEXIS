"""Specialists see published catalogue facts only. Validate every nomination before use."""

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass

from pydantic import ValidationError

from app.agents import hidden_gems, sci_fi, thriller
from app.schemas.mission_schema import Agent, Criteria, Film, Focus, Nomination, Recognition


@dataclass(frozen=True)
class Evidence:
    film: Film
    investigate: bool
    focus: Focus | None
    comparison: Recognition | None


@dataclass(frozen=True)
class Specialist:
    version: str
    strategy: str
    propose: Callable[[Evidence], Nomination | None]


REGISTRY: dict[Agent, Specialist] = {
    "thriller": Specialist(
        thriller.VERSION,
        "genre and investigation tags",
        lambda e: thriller.propose(e.film, investigate=e.investigate),
    ),
    "sci_fi": Specialist(
        sci_fi.VERSION, "genre and thematic tags", lambda e: sci_fi.propose(e.film, e.focus)
    ),
    "hidden_gems": Specialist(
        hidden_gems.VERSION,
        "relative vote count",
        lambda e: hidden_gems.propose(e.film, e.comparison),
    ),
}


def facts(film: Film, pool: list[Film], spec: Criteria) -> Evidence:
    return Evidence(
        film,
        spec.intent == "investigation",
        spec.sci_fi_focus,
        hidden_gems.compare(film, pool) if "hidden_gems" in spec.selected else None,
    )


def supported(agent: Agent, proposal: Nomination, data: Evidence) -> bool:
    film = data.film
    key = film.tmdb_id
    if proposal.tmdb_id != key:
        return False
    refs = proposal.evidence
    if agent == "hidden_gems":
        c = data.comparison
        return c is not None and c.votes < c.median_votes and refs == [f"{key}/votes/{c.votes}"]
    if agent == "thriller":
        if not film.thriller or refs[:1] != [f"{key}/genre/53"]:
            return False
        if not data.investigate:
            return len(refs) == 1
        names = thriller.INVESTIGATION
    elif agent == "sci_fi":
        if not film.sci_fi or refs[:1] != [f"{key}/genre/878"]:
            return False
        names = sci_fi.TOPICS[data.focus] if data.focus else sci_fi.KEYWORDS
    else:
        return False
    allowed = {
        f"{key}/keyword/{i}"
        for i, name in film.keywords.items()
        if name in names and i.isdecimal() and int(i) > 0
    }
    if agent == "thriller":
        return len(refs) == 2 and refs[1] in allowed
    return (not data.focus or bool(allowed)) and refs[1:] == sorted(allowed)


def eligible(spec: Criteria, sources: dict[Agent, list[str]]) -> bool:
    if spec.intent in ("thriller", "investigation") and "thriller" not in sources:
        return False
    if spec.sci_fi_focus and "sci_fi" not in sources:
        return False
    return bool(sources) or spec.intent == "filters"


def abstention(agent: Agent, data: Evidence) -> str:
    if agent == "thriller":
        return "missing_investigation_evidence" if data.film.thriller else "wrong_genre"
    if agent == "sci_fi":
        return "missing_focus_evidence" if data.film.sci_fi else "wrong_genre"
    return "insufficient_vote_evidence" if data.comparison is None else "not_below_median"


def evaluate(agent: Agent, data: Evidence) -> tuple[str, list[str]]:
    # Keep an optional policy failure local. Never expose exception text or
    # allow the policy to mutate the catalogue used for other checks.
    try:
        raw = REGISTRY[agent].propose(deepcopy(data))
    except Exception:
        return "specialist_failed", []
    if raw is None:
        return abstention(agent, data), []
    try:
        proposal = Nomination.model_validate(raw)
    except ValidationError:
        return "unsupported_evidence", []
    if not supported(agent, proposal, data):
        return "unsupported_evidence", []
    return "accepted", proposal.evidence
