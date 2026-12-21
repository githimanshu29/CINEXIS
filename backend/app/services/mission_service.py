from time import monotonic
from uuid import UUID

import psycopg
from langgraph.checkpoint.memory import InMemorySaver
from langsmith import tracing_context
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.agents import thriller
from app.intelligence.scoring import rank
from app.memory.dimensions import DIMENSIONS
from app.orchestration import mission_graph as graph
from app.repositories import mission_repository as repo
from app.repositories import prediction_repository, profile_repository
from app.schemas.mission_schema import (
    Card,
    Criteria,
    Failure,
    Film,
    MissionCreate,
    MissionPreview,
    MissionView,
    Nomination,
    Step,
)
from app.schemas.profile_schema import TasteProfile
from app.schemas.scoring_schema import Candidate, Pool
from app.services import profile_service
from app.services.discovery_catalogue import DiscoveryCatalogue, FixtureCatalogue
from app.services.tmdb import CatalogueError, TmdbClient


def _summary(state: dict) -> dict:
    return {
        "trace": state.get("trace", []),
        "branch": state.get("branch"),
        "specialist_version": thriller.VERSION
        if any(s["node"] == "thriller" for s in state.get("trace", []))
        else None,
        "rejected": state.get("rejected", {}),
        "results": [],
    }


def _rank(
    spec: Criteria,
    state: dict,
    profile: TasteProfile,
    seen: set[int],
    observations: list[Candidate],
) -> dict:
    started = monotonic()
    report = _summary(state)
    rejected = dict(report["rejected"])
    notes = {c.tmdb_id: c for c in observations}
    films = {}
    for item in state["accepted"]:
        film = Film.model_validate(item["film"])
        proposal = Nomination.model_validate(item["nomination"])
        key = film.tmdb_id
        if not graph.supported(film, proposal, spec.intent) or graph.blocked(film, spec):
            rejected[str(key)] = "unverified"
        else:
            films[key] = (film, proposal)
    candidates = {k: notes.get(k) or Candidate(tmdb_id=k) for k in films}
    pool = Pool(
        candidates=list(candidates.values()),
        exclude=spec.exclude,
        limit=spec.limit,
    )
    ranked = rank(pool, profile, seen)
    rejected.update({str(k): v for k, v in ranked.excluded.items()})
    cards = []
    for movie in ranked.results:
        film, proposal = films[movie.tmdb_id]
        features = candidates[movie.tmdb_id].features
        missing = [
            dim.value for dim in DIMENSIONS if dim not in features or not features[dim].reliability
        ]
        caution = None
        if spec.intent != "filters" and "psychological_tension" in missing:
            caution = "Thriller genre does not establish how intense this film feels."
        cards.append(
            Card(
                tmdb_id=film.tmdb_id,
                title=film.title,
                year=film.year,
                runtime=film.runtime,
                language=film.language,
                evidence=proposal.evidence,
                fit=movie.fit,
                coverage=movie.coverage,
                basis=movie.basis,
                explanation=movie.explanation,
                unknown=missing,
                caution=caution,
            ).model_dump(mode="json")
        )
    step = Step(
        node="rank", action=f"{len(cards)} selected", elapsed_ms=int((monotonic() - started) * 1000)
    )
    report.update(
        trace=[*report["trace"], step.model_dump()],
        results=cards,
        rejected=rejected,
        profile_version=profile.version,
        scorer_version=ranked.scorer_version,
        rules_version=ranked.rules_version,
    )
    return report


def preview(data: MissionPreview) -> MissionView:
    profile = profile_service.preview(data.history)
    catalogue = FixtureCatalogue()
    with tracing_context(enabled=False):
        workflow = graph.build(data, catalogue, lambda: None, InMemorySaver())
        state = workflow.invoke(
            {"trace": []}, {"configurable": {"thread_id": "preview"}}, durability="sync"
        )
    report = _rank(data, state, profile, set(data.seen), catalogue.observations)
    return MissionView(
        id=None,
        source="fixture",
        status="completed",
        attempts=1,
        graph_version=graph.VERSION,
        catalogue_calls=0,
        reason=None if report["results"] else "no_verified_matches",
        **report,
    )


def _view(row) -> MissionView:
    return MissionView(
        id=row.id,
        source="tmdb",
        status=row.status,
        graph_version=row.graph_version,
        attempts=row.attempts,
        catalogue_calls=row.catalogue_calls,
        reason=row.reason,
        created_at=row.created_at,
        completed_at=row.completed_at,
        **(row.report or _summary({})),
    )


def read(session: Session, key: UUID) -> MissionView:
    return _view(repo.get(session, key))


def start(session: Session, spec: MissionCreate, client: TmdbClient) -> MissionView:
    with session.begin():
        row, created = repo.create(session, spec, graph.VERSION)
        if not created:
            return _view(row)
    return _run(session, spec, client, 1)


def resume(session: Session, key: UUID, client: TmdbClient) -> MissionView:
    with session.begin():
        row = repo.get(session, key, lock=True)
        if not repo.claim(session, row, graph.VERSION):
            return _view(row)
        spec = MissionCreate(id=key, **row.spec)
        attempt = row.attempts
        fresh = row.catalogue_calls == 0
    return _run(session, spec, client, attempt, fresh=fresh)


def cancel(session: Session, key: UUID) -> MissionView:
    with session.begin():
        row = repo.get(session, key, lock=True)
        if row.status in {"running", "paused", "retryable"}:
            running = row.status == "running"
            row.status = "cancelled"
            row.reason = "cancelled"
            if not running:
                repo.clear(session, key)
        return _view(row)


def _save_progress(session, spec, attempt, state, status, reason):
    with session.begin():
        row = repo.get(session, spec.id, lock=True)
        if row.status == "cancelled":
            repo.clear(session, spec.id)
        elif row.status == "running" and row.attempts == attempt:
            if status == "retryable" and (
                row.attempts >= repo.MAX_ATTEMPTS or row.catalogue_calls >= repo.MAX_CALLS
            ):
                status = "failed"
            row.status = status
            row.reason = reason
            failures = list(row.report.get("failures", []))
            if status in {"retryable", "failed"}:
                node = "checkpoint"
                if reason.startswith("catalogue_"):
                    node = "inspect" if state.get("pending") else "search"
                failures.append(Failure(attempt=attempt, node=node, reason=reason).model_dump())
            row.report = _summary(state) | {"failures": failures}
            if status == "failed":
                repo.clear(session, spec.id)
        return _view(row)


def _publish(session, spec, attempt, state):
    with session.begin():
        row = repo.get(session, spec.id, lock=True)
        repo.check(session, row, attempt)
        # Profile and linked viewings are intentionally read only at publication.
        current = profile_repository.state(session, write=False)
        profile = profile_service.snapshot(session, current)
        ids = {item["film"]["tmdb_id"] for item in state["accepted"]}
        seen = prediction_repository.logged_ids(session, ids)
        row.report = _rank(spec, state, profile, seen, spec.observations) | {
            "failures": row.report.get("failures", [])
        }
        repo.check(session, row, attempt)
        row.status = "completed"
        row.reason = None if row.report["results"] else "no_verified_matches"
        row.completed_at = func.clock_timestamp()
        repo.clear(session, spec.id)
        session.flush()
        return _view(row)


def _run(
    session: Session, spec: MissionCreate, client: TmdbClient, attempt: int, *, fresh: bool = True
) -> MissionView:
    config = {"configurable": {"thread_id": str(spec.id)}, "recursion_limit": 32}
    state = {}

    def reserve():
        repo.reserve_call(session, spec.id, attempt)

    try:
        with tracing_context(enabled=False), repo.checkpoints(session) as saver:
            workflow = graph.build(
                spec,
                DiscoveryCatalogue(client),
                reserve,
                saver,
                pause=spec.pause_after_search and attempt == 1,
            )
            snapshot = workflow.get_state(config)
            if not fresh and not snapshot.values:
                raise repo.Stopped("missing_checkpoint")
            try:
                if not snapshot.values or snapshot.next:
                    workflow.invoke(
                        None if snapshot.values else {"trace": []}, config, durability="sync"
                    )
            finally:
                snapshot = workflow.get_state(config)
                state = snapshot.values
            if snapshot.next:
                return _save_progress(session, spec, attempt, state, "paused", "after_search")
        return _publish(session, spec, attempt, state)
    except CatalogueError as exc:
        return _save_progress(session, spec, attempt, state, "retryable", f"catalogue_{exc.status}")
    except repo.Stopped as exc:
        return _save_progress(session, spec, attempt, state, "failed", str(exc))
    except psycopg.Error:
        return _save_progress(session, spec, attempt, state, "retryable", "checkpoint_unavailable")
