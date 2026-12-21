"""Score development missions only. Label sets are read by the reviewer, never the router."""

from pathlib import Path
from time import perf_counter

from pydantic import TypeAdapter

from app.agents.sci_fi import TOPICS
from app.agents.thriller import INVESTIGATION
from app.evaluation.catalogue import Snapshot
from app.schemas.mission_schema import Agent, MissionPreview
from app.schemas.viewing_schema import Input
from app.services.mission_service import preview


class Case(Input):
    id: str
    rubric: str
    request: MissionPreview
    executed: list[Agent]
    allowed: list[int]
    relevant: list[int]


def cases() -> list[Case]:
    raw = Path(__file__).with_name("development.json").read_text(encoding="utf-8")
    return TypeAdapter(list[Case]).validate_json(raw)


def _direct_match(movie, spec):
    # The direct comparator gets the same hard genre and keyword filters.
    names = set(movie.keywords.values())
    if spec.intent in ("thriller", "investigation") and not movie.thriller:
        return False
    if spec.intent == "investigation" and not names.intersection(INVESTIGATION):
        return False
    if spec.sci_fi_focus:
        return movie.sci_fi and bool(names.intersection(TOPICS[spec.sci_fi_focus]))
    return True


class DirectSnapshot(Snapshot):
    def __init__(self, request: MissionPreview):
        self.request = request

    def details(self, key: int, *, keywords: bool):
        movie = super().details(key, keywords=True)
        return movie if _direct_match(movie, self.request) else None


def _unsupported(card) -> list[str]:
    movie = Snapshot.films.get(card.tmdb_id)
    if movie is None:
        return card.evidence
    key = movie.tmdb_id
    known = {f"{key}/details"}
    if movie.thriller:
        known.add(f"{key}/genre/53")
    if movie.sci_fi:
        known.add(f"{key}/genre/878")
    if movie.votes is not None:
        known.add(f"{key}/votes/{movie.votes}")
    known.update(f"{key}/keyword/{i}" for i in movie.keywords)
    return sorted(set(card.evidence) - known)


def _run(case: Case, *, direct: bool) -> dict:
    spec = case.request
    start = perf_counter()
    if direct:
        spec = spec.model_copy(update={"intent": "filters", "agents": None, "sci_fi_focus": None})
    result = preview(spec, catalogue=DirectSnapshot(case.request) if direct else Snapshot())
    cards = result.results
    elapsed = (perf_counter() - start) * 1000
    ids = [card.tmdb_id for card in cards]
    executed = sorted(result.specialist_versions)
    expected = [] if direct else sorted(case.executed)
    hard = set(case.allowed)
    relevant = set(case.relevant)
    valid = set(ids) & Snapshot.films.keys()
    passes = valid & hard
    return {
        "ids": ids,
        "valid_ids": len(valid),
        "hard_passes": len(passes),
        "hard_failures": sorted(set(ids) - hard),
        "unsupported": [ref for c in cards for ref in _unsupported(c)],
        "executed": executed,
        "tools_correct": executed == expected,
        "eligible_coverage": len(passes) / len(hard) if hard else None,
        "relevant_hits": len(passes & relevant),
        "missed_relevant": sorted(relevant - passes),
        "off_rubric": sorted(set(ids) - relevant),
        "fixture_reads": sum(step.node in {"search", "inspect"} for step in result.trace),
        "external_calls": result.catalogue_calls,
        "elapsed_ms": round(elapsed, 3),
    }


def development() -> list[dict]:
    reports = []
    for case in cases():
        direct = _run(case, direct=True)
        routed = _run(case, direct=False)
        unique = (set(routed["ids"]) - set(direct["ids"])) & set(case.allowed)
        reports.append(
            {
                "id": case.id,
                "rubric": case.rubric,
                "direct": direct,
                "routed": routed,
                "unique_to_agents": sorted(unique),
            }
        )
    return reports
