"""Only public catalogue projections and tool progress belong in a checkpoint."""

from datetime import UTC, datetime
from time import monotonic
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from app.agents import registry
from app.schemas.mission_schema import Criteria, Film, MissionCreate, Step
from app.services.discovery_catalogue import MAX_DETAILS, valid_id
from app.services.tmdb import CatalogueError

VERSION = "manual-2"


class State(TypedDict, total=False):
    branch: str
    pending: list[int]
    signals: list[dict]
    films: list[dict]
    accepted: dict[str, dict]
    selected_agents: list[str]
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
    if spec.origin_country and spec.origin_country not in film.countries:
        return "country"
    return None


def build(spec: Criteria, catalogue, before_call, saver, *, pause: bool = False):
    if spec.routing:
        raise ValueError("Resolve the discovery brief before building the graph")

    def trace(state, name, action, start, key=None):
        item = Step(
            node=name, action=action, tmdb_id=key, elapsed_ms=int((monotonic() - start) * 1000)
        )
        return [*state.get("trace", []), item.model_dump()]

    def route(state):
        start = monotonic()
        branch = (
            "direct"
            if not spec.selected
            else ("thriller" if spec.selected == ["thriller"] else "specialists")
        )
        return {
            "branch": branch,
            "selected_agents": spec.selected,
            "trace": trace(state, "route", branch, start),
        }

    def search(state):
        start = monotonic()
        before_call()
        ids = catalogue.search(spec)
        signals = []
        tips = []
        if isinstance(spec, MissionCreate) and spec.signals_region:
            for feed in ("trending", "now_playing"):
                before_call()
                try:
                    matches = catalogue.feed(feed, spec.signals_region)
                    retrieved = datetime.now(UTC).isoformat()
                except CatalogueError:
                    matches = []
                    retrieved = None
                signals.append(
                    {
                        "feed": feed,
                        "region": spec.signals_region if feed == "now_playing" else None,
                        "retrieved_at": retrieved,
                        "status": "available" if retrieved else "unavailable",
                        "ids": matches,
                    }
                )
                # Reserve at most one early inspection per feed. Common verification still applies.
                for key in matches:
                    if key not in spec.exclude and key not in tips:
                        tips.append(key)
                        break
        ids = [*tips, *ids]
        unique = dict.fromkeys(i for i in ids if valid_id(i))
        rejected = {str(i): "excluded" for i in unique if i in spec.exclude}
        limit = min(MAX_DETAILS, getattr(catalogue, "detail_limit", MAX_DETAILS))
        pending = [i for i in unique if i not in spec.exclude][:limit]
        return {
            "pending": pending,
            "signals": signals,
            "rejected": rejected,
            "films": [],
            "accepted": {},
            "trace": trace(state, "search", f"{len(pending)} candidates", start),
        }

    def inspect(state):
        start = monotonic()
        key = state["pending"][0]
        before_call()
        reason = "invalid_details"
        film = None
        try:
            row = catalogue.details(
                key, keywords=spec.intent == "investigation" or "sci_fi" in spec.selected
            )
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
            "films": [*state["films"], film] if film else state["films"],
            "pending": state["pending"][1:],
            "rejected": state["rejected"] | ({str(key): reason} if reason else {}),
            "trace": trace(state, "inspect", reason or "verified", start, key),
        }

    def judge(state):
        pool = [Film.model_validate(raw) for raw in state["films"]]
        accepted = {}
        rejected = dict(state["rejected"])
        steps = []
        for film in pool:
            key = str(film.tmdb_id)
            if not spec.selected:
                accepted[key] = {}
                steps.append(
                    Step(
                        node="direct", action="accepted", tmdb_id=film.tmdb_id, elapsed_ms=0
                    ).model_dump()
                )
                continue
            facts = registry.facts(film, pool, spec)
            sources = {}
            reasons = {}
            for agent in spec.selected:
                start = monotonic()
                action, refs = registry.evaluate(agent, facts)
                if refs:
                    sources[agent] = refs
                reasons[agent] = action
                steps.append(
                    Step(
                        node=agent,
                        action=action,
                        tmdb_id=film.tmdb_id,
                        elapsed_ms=int((monotonic() - start) * 1000),
                    ).model_dump()
                )
            if registry.eligible(spec, sources):
                accepted[key] = sources
            elif spec.intent in ("investigation", "thriller") and "thriller" not in sources:
                rejected[key] = reasons["thriller"]
            elif spec.sci_fi_focus and "sci_fi" not in sources:
                rejected[key] = reasons["sci_fi"]
            else:
                rejected[key] = (
                    next(iter(reasons.values())) if len(reasons) == 1 else "no_verified_support"
                )
        return {"trace": [*state["trace"], *steps], "accepted": accepted, "rejected": rejected}

    def after_inspect(state):
        if state["pending"]:
            return "inspect"
        return state["branch"] if state["films"] else END

    graph = StateGraph(State)
    graph.add_node("route", route)
    graph.add_node("search", search)
    graph.add_node("inspect", inspect)
    branches = ["direct", "thriller", "specialists"]
    for name in branches:
        graph.add_node(name, judge)
        graph.add_edge(name, END)
    graph.add_edge(START, "route")
    graph.add_edge("route", "search")
    graph.add_conditional_edges(
        "search", lambda state: "inspect" if state["pending"] else END, ["inspect", END]
    )
    graph.add_conditional_edges("inspect", after_inspect, ["inspect", *branches, END])
    return graph.compile(checkpointer=saver, interrupt_before=["inspect"] if pause else None)
