"""Only public catalogue projections and tool progress belong in a checkpoint."""

from time import monotonic
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from app.agents import thriller
from app.schemas.mission_schema import Criteria, Film, Nomination, Step
from app.services.discovery_catalogue import MAX_DETAILS, valid_id
from app.services.tmdb import CatalogueError

VERSION = "manual-1"


class State(TypedDict, total=False):
    branch: str
    pending: list[int]
    film: dict | None
    accepted: list[dict]
    rejected: dict[str, str]
    trace: list[dict]


def blocked(film: Film, spec: Criteria) -> str | None:
    if film.tmdb_id in spec.exclude:
        return "excluded"
    if spec.year_from and (film.year is None or film.year < spec.year_from):
        return "year"
    if spec.year_to and (film.year is None or film.year > spec.year_to):
        return "year"
    if spec.max_runtime and (film.runtime is None or film.runtime > spec.max_runtime):
        return "runtime"
    if spec.original_language and film.language != spec.original_language:
        return "language"
    return None


def supported(film: Film, nomination: Nomination, intent: str) -> bool:
    if nomination.tmdb_id != film.tmdb_id:
        return False
    if intent == "filters":
        return nomination.evidence == [f"{film.tmdb_id}/details"]
    if not film.thriller or nomination.evidence[:1] != [f"{film.tmdb_id}/genre/53"]:
        return False
    if intent == "thriller":
        return len(nomination.evidence) == 1
    allowed = {
        f"{film.tmdb_id}/keyword/{key}"
        for key, name in film.keywords.items()
        if name in thriller.INVESTIGATION and key.isdecimal() and int(key) > 0
    }
    return len(nomination.evidence) == 2 and nomination.evidence[1] in allowed


def build(spec: Criteria, catalogue, before_call, saver, *, pause: bool = False):
    def trace(state, name, action, start, key=None):
        item = Step(
            node=name, action=action, tmdb_id=key, elapsed_ms=int((monotonic() - start) * 1000)
        )
        return [*state.get("trace", []), item.model_dump()]

    def route(state):
        start = monotonic()
        branch = "direct" if spec.intent == "filters" else "thriller"
        return {"branch": branch, "trace": trace(state, "route", branch, start)}

    def search(state):
        start = monotonic()
        before_call()
        ids = catalogue.search(spec)
        unique = dict.fromkeys(i for i in ids if valid_id(i))
        rejected = {str(i): "excluded" for i in unique if i in spec.exclude}
        pending = [i for i in unique if i not in spec.exclude][:MAX_DETAILS]
        return {
            "pending": pending,
            "rejected": rejected,
            "accepted": [],
            "trace": trace(state, "search", f"{len(pending)} candidates", start),
        }

    def inspect(state):
        start = monotonic()
        key = state["pending"][0]
        before_call()
        reason = "invalid_details"
        film = None
        try:
            row = catalogue.details(key, keywords=spec.intent == "investigation")
            if row is not None and row.tmdb_id == key:
                reason = blocked(row, spec)
                if not reason:
                    film = row.model_dump()
        except ValidationError:
            pass
        except CatalogueError as exc:
            if exc.status != 404:
                raise
            reason = "not_found"
        return {
            "film": film,
            "pending": state["pending"][1:],
            "rejected": state["rejected"] | ({str(key): reason} if reason else {}),
            "trace": trace(state, "inspect", reason or "verified", start, key),
        }

    def judge(state):
        start = monotonic()
        film = Film.model_validate(state["film"])
        if state["branch"] == "direct":
            nomination = Nomination(tmdb_id=film.tmdb_id, evidence=[f"{film.tmdb_id}/details"])
        else:
            nomination = thriller.propose(film, investigate=spec.intent == "investigation")
        if nomination is None:
            reason = "missing_investigation_evidence" if film.thriller else "wrong_genre"
        elif not supported(film, nomination, spec.intent):
            reason = "unsupported_evidence"
        else:
            reason = None
        patch = {"trace": trace(state, state["branch"], reason or "accepted", start, film.tmdb_id)}
        if reason:
            patch["rejected"] = state["rejected"] | {str(film.tmdb_id): reason}
        else:
            patch["accepted"] = [
                *state["accepted"],
                {"film": state["film"], "nomination": nomination.model_dump()},
            ]
        return patch

    def next_detail(state):
        return "inspect" if state["pending"] else END

    graph = StateGraph(State)
    graph.add_node("route", route)
    graph.add_node("search", search)
    graph.add_node("inspect", inspect)
    graph.add_node("thriller", judge)
    graph.add_node("direct", judge)
    graph.add_edge(START, "route")
    graph.add_edge("route", "search")
    graph.add_conditional_edges("search", next_detail, ["inspect", END])
    graph.add_conditional_edges(
        "inspect",
        lambda s: s["branch"] if s["film"] else next_detail(s),
        ["direct", "thriller", "inspect", END],
    )
    for name in ("direct", "thriller"):
        graph.add_conditional_edges(name, next_detail, ["inspect", END])
    return graph.compile(checkpointer=saver, interrupt_before=["inspect"] if pause else None)
