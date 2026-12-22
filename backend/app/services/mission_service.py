from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import UUID

import psycopg
from langgraph.checkpoint.memory import InMemorySaver
from langsmith import tracing_context
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents import registry, sci_fi, thriller
from app.config.database import Settings
from app.intelligence.scoring import rank
from app.memory.dimensions import DIMENSIONS
from app.models.mission_model import Mission
from app.orchestration import mission_graph as graph
from app.repositories import mission_repository as repo
from app.repositories import prediction_repository, profile_repository, schedule_repository
from app.schemas.mission_schema import (
    Card,
    Criteria,
    Discovery,
    Failure,
    Film,
    Match,
    MissionCreate,
    MissionPreview,
    MissionView,
    Nomination,
    RunSummary,
    SavedCard,
    Shelf,
    ShelfCard,
    Step,
)
from app.schemas.profile_schema import TasteProfile
from app.schemas.scoring_schema import Candidate, Pool
from app.services import (
    gateway_service,
    mission_routing,
    movie_service,
    prediction_service,
    profile_service,
)
from app.services.discovery_catalogue import DiscoveryCatalogue, FixtureCatalogue
from app.services.tmdb import CatalogueError, TmdbClient


def _summary(state: dict) -> dict:
    return {
        "trace": state.get("trace", []),
        "branch": state.get("branch"),
        "selected_agents": state.get("selected_agents", []),
        "specialist_versions": {
            agent: registry.REGISTRY[agent].version
            for agent in state.get("selected_agents", [])
            if any(s["node"] == agent for s in state.get("trace", []))
        },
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
    now: datetime,
    suppressed: dict[int, str] | None = None,
    images: dict | None = None,
) -> dict:
    started = monotonic()
    report = _summary(state)
    rejected = dict(report["rejected"])
    notes = {c.tmdb_id: c for c in observations}
    films = {}
    inspected = [Film.model_validate(raw) for raw in state["films"]]
    verified = {f.tmdb_id: f for f in inspected if not graph.blocked(f, spec)}
    for raw_key, proposals in state["accepted"].items():
        key = int(raw_key)
        if suppressed and key in suppressed:
            rejected[raw_key] = suppressed[key]
            continue
        film = verified.get(key)
        if film is None:
            rejected[raw_key] = "unverified"
            continue
        facts = registry.facts(film, list(verified.values()), spec)
        sources = {
            agent: refs
            for agent, refs in proposals.items()
            if agent in spec.selected
            and registry.supported(agent, Nomination(tmdb_id=key, evidence=refs), facts)
        }
        if not registry.eligible(spec, sources):
            rejected[raw_key] = "unverified"
            continue
        films[key] = (film, sources, facts)
    candidates = {k: notes.get(k) or Candidate(tmdb_id=k) for k in films}
    pool = Pool(
        candidates=list(candidates.values()),
        exclude=spec.exclude,
        limit=spec.limit,
    )
    active = spec.context is not None and now < spec.context.expires_at
    report["context_status"] = "active" if active else ("expired" if spec.context else "absent")
    report["context_checked_at"] = now.isoformat()
    languages = (
        {k: film.language for k, (film, _, _) in films.items()}
        if spec.diversify_languages
        else None
    )
    ranked = rank(
        pool,
        profile,
        seen,
        context=spec.context.preferences if active else None,
        languages=languages,
    )
    rejected.update({str(k): v for k, v in ranked.excluded.items()})
    cards = []
    for movie in ranked.results:
        film, sources, facts = films[movie.tmdb_id]
        evidence = list(dict.fromkeys(ref for refs in sources.values() for ref in refs))
        if not spec.selected:
            evidence = [f"{movie.tmdb_id}/details"]
        features = candidates[movie.tmdb_id].features
        missing = [
            dim.value for dim in DIMENSIONS if dim not in features or not features[dim].reliability
        ]
        caution = None
        if "thriller" in sources and "psychological_tension" in missing:
            caution = "Thriller genre does not establish how intense this film feels."
        explanation = movie.explanation
        if (
            movie.rank_before_diversity is not None
            and movie.rank_before_diversity != len(cards) + 1
        ):
            explanation += " Language variety changed the order among tied films."
        if any(c.preference_status == "temporary" for c in movie.contributions):
            explanation += " Includes a temporary preference."
        if "hidden_gems" in sources:
            explanation += " Fewer votes than the inspected median. This measures recognition only."
        poster = movie_service.image_url(images or {}, film.poster_path, "poster")
        cards.append(
            Card(
                rank_before_diversity=movie.rank_before_diversity,
                poster_url=poster or movie_service.PLACEHOLDER,
                poster_is_placeholder=poster is None,
                countries=film.countries,
                tmdb_id=film.tmdb_id,
                title=film.title,
                year=film.year,
                runtime=film.runtime,
                language=film.language,
                evidence=evidence,
                contributors=sources,
                recognition=facts.comparison if "hidden_gems" in sources else None,
                sci_fi_signals=sci_fi.signals(film, spec.sci_fi_focus)
                if "sci_fi" in sources
                else {},
                contributions=[
                    Match(**c.model_dump(exclude={"sources"})) for c in movie.contributions
                ],
                skipped=movie.skipped,
                fit=movie.fit,
                coverage=movie.coverage,
                basis=movie.basis,
                explanation=explanation,
                unknown=missing,
                caution=caution,
            ).model_dump(mode="json")
        )
    signals = []
    for signal in state.get("signals", []):
        status = signal["status"]
        if status == "available":
            age = now - datetime.fromisoformat(signal["retrieved_at"])
            if not timedelta(0) <= age < timedelta(days=1):
                status = "stale"
        matches = (
            [c["tmdb_id"] for c in cards if c["tmdb_id"] in signal["ids"]]
            if status == "available"
            else []
        )
        signals.append(
            {k: v for k, v in signal.items() if k != "ids"} | {"status": status, "matches": matches}
        )
    report["signals"] = signals
    step = Step(
        node="rank", action=f"{len(cards)} selected", elapsed_ms=int((monotonic() - started) * 1000)
    )
    report.update(
        shortfall=spec.limit - len(cards),
        trace=[*report["trace"], step.model_dump()],
        results=cards,
        rejected=rejected,
        profile_version=profile.version,
        scorer_version=ranked.scorer_version,
        rules_version=ranked.rules_version,
    )
    return report


def preview(data: MissionPreview, *, catalogue: FixtureCatalogue | None = None) -> MissionView:
    choice = None
    if data.routing:
        choice = gateway_service.local_choice(data.routing)
        data = mission_routing.apply_choice(data, choice)
    profile = profile_service.preview(data.history)
    catalogue = catalogue or FixtureCatalogue()
    with tracing_context(enabled=False):
        workflow = graph.build(data, catalogue, lambda: None, InMemorySaver())
        state = workflow.invoke(
            {"trace": []}, {"configurable": {"thread_id": "preview"}}, durability="sync"
        )
    report = _rank(data, state, profile, set(data.seen), catalogue.observations, datetime.now(UTC))
    return MissionView(
        id=None,
        routing=choice,
        source="fixture",
        status="completed",
        attempts=1,
        graph_version=graph.VERSION,
        catalogue_calls=0,
        reason=None if report["results"] else "no_verified_matches",
        **report,
    )


def view(row) -> MissionView:
    result = MissionView(
        id=row.id,
        scheduled_for=row.scheduled_for,
        source="tmdb",
        status=row.status,
        graph_version=row.graph_version,
        attempts=row.attempts,
        catalogue_calls=row.catalogue_calls,
        reason=row.reason,
        created_at=row.created_at,
        completed_at=row.completed_at,
        **(_summary({}) | row.report),
    )
    # Publication remains historical. Feed badges shown later must age out.
    now = datetime.now(UTC)
    for signal in result.signals:
        if signal.status == "available" and (
            signal.retrieved_at is None or now - signal.retrieved_at >= timedelta(days=1)
        ):
            signal.status = "stale"
            signal.matches = []
    return result


def read(session: Session, key: UUID) -> MissionView:
    return view(repo.get(session, key))


def history(
    session: Session, limit: int, offset: int, status: str | None, scheduled: bool | None
) -> list[RunSummary]:
    items = []
    for row in repo.history(session, limit, offset, status, scheduled):
        route = row.report.get("routing") or {}
        items.append(
            RunSummary(
                id=row.id,
                created_at=row.created_at,
                scheduled_for=row.scheduled_for,
                intent=row.spec["intent"],
                status=row.status,
                reason=row.reason,
                catalogue_calls=row.catalogue_calls,
                result_count=len(row.report.get("results", [])),
                selected_agents=row.report.get("selected_agents", []),
                routing_mode=route.get("mode"),
                model_attempts=len(route.get("attempts", [])),
            )
        )
    return items


def saved(session: Session, limit: int, offset: int) -> list[SavedCard]:
    return [
        SavedCard(mission_id=row.id, saved_at=saved_at, card=card)
        for row, key, saved_at in repo.saved(session, limit, offset)
        for card in row.report.get("results", [])
        if card["tmdb_id"] == key
    ]


def _slots(root: Mission, swaps: list[Mission]):
    # Replay only successful swaps. A stale or empty child cannot erase another pick.
    slots = [(root, c) for c in root.report["results"]]
    for child in swaps:
        if child.status != "completed" or not child.report["results"]:
            continue
        new = child.report["results"][0]
        if any(card["tmdb_id"] == new["tmdb_id"] for _, card in slots):
            continue
        for i, (_, card) in enumerate(slots):
            if card["tmdb_id"] == child.report["swap"]["target"]:
                slots[i] = (child, new)
                break
    return slots


def _shelf(session: Session, root: Mission | None) -> Shelf | None:
    if root is None:
        return None
    slots = _slots(root, repo.swaps(session, root.id))
    ids = {c["tmdb_id"] for _, c in slots}
    hidden = prediction_repository.logged_ids(session, ids)
    hidden.update(schedule_repository.suppressed(session, ids, scheduled=False))
    receipts = repo.receipts(session, {row.id for row, _ in slots})
    original = view(root)
    results = []
    for position, (row, card) in enumerate(slots, 1):
        key = card["tmdb_id"]
        if key in hidden or (row.id, key, "dismissed") in receipts:
            continue
        signals = original.signals if row is root else view(row).signals
        results.append(
            ShelfCard(
                **card,
                mission_id=row.id,
                position=position,
                shown=(row.id, key, "shown") in receipts,
                saved=(row.id, key, "saved") in receipts,
                signals=[s for s in signals if key in s.matches],
            )
        )
    return Shelf(
        id=root.id,
        completed_at=root.completed_at,
        limit=root.spec["limit"],
        selected_agents=original.selected_agents,
        context_status=original.context_status,
        signals=original.signals,
        rejected=original.rejected,
        hidden_count=len(slots) - len(results),
        results=results,
    )


def discover(session: Session) -> Discovery:
    return Discovery(
        manual=_shelf(session, repo.latest_manual(session)),
        scheduled=_shelf(session, schedule_repository.latest(session, published=True)),
    )


def replacement(
    session: Session, source: UUID, key: UUID, client: TmdbClient, target: int | None = None
) -> MissionView:
    with session.begin():
        row = repo.get(session, source, lock=True)
        if row.status != "completed" or not row.report["results"]:
            raise repo.MissionConflict("A replacement requires a published shortlist")
        spec = MissionCreate(id=source, **row.spec)
        if spec.routing:
            from app.schemas.gateway_schema import RouteResult

            try:
                spec = mission_routing.apply_choice(
                    spec, RouteResult.model_validate(row.report.get("routing"))
                )
            except (ValueError, repo.Stopped) as exc:
                raise repo.MissionConflict("Original strategy unavailable") from exc
        excluded = set(spec.exclude) | {card["tmdb_id"] for card in row.report["results"]}
        swap = None
        if target is not None:
            swap = {"source": str(source), "target": target}
            previous = session.get(Mission, key)
            if previous is not None:
                if previous.report.get("swap") != swap:
                    raise repo.MissionConflict("Replacement ID already used")
                return view(previous)
            if "swap" in row.report:
                raise repo.MissionConflict("Use the original shortlist")
            children = repo.swaps(session, source)
            now = _publication_time(session)
            if any(c.status == "running" and c.deadline >= now for c in children):
                raise repo.MissionConflict("Another swap is in progress")
            if target not in {c["tmdb_id"] for _, c in _slots(row, children)}:
                raise repo.MissionConflict("That film is no longer on the shortlist")
            excluded.update(
                c["tmdb_id"] for child in children for c in child.report.get("results", [])
            )
        if len(excluded) > 500:
            raise repo.MissionConflict("Replacement exceeds the exclusion limit")
        fresh = MissionCreate.model_validate(
            spec.model_dump()
            | {"id": key, "limit": 1, "pause_after_search": False, "exclude": sorted(excluded)}
        )
        child, created = repo.create(session, fresh, graph.VERSION, swap=swap)
        if not created:
            return view(child)
    return execute_claim(session, fresh, client, 1)


def start(
    session: Session, spec: MissionCreate, client: TmdbClient, settings: Settings | None = None
) -> MissionView:
    with session.begin():
        row, created = repo.create(session, spec, graph.VERSION)
        if not created:
            return view(row)
    return execute_claim(session, spec, client, 1, settings=settings)


def resume(
    session: Session, key: UUID, client: TmdbClient, settings: Settings | None = None
) -> MissionView:
    with session.begin():
        row = repo.get(session, key, lock=True)
        if row.scheduled_for is not None and row.status in {"running", "paused", "retryable"}:
            raise repo.MissionConflict("Scheduled work can only resume through the scheduler")
        if not repo.claim(session, row, graph.VERSION):
            return view(row)
        spec = MissionCreate(id=key, **row.spec)
        attempt = row.attempts
        fresh = row.catalogue_calls == 0
    return execute_claim(session, spec, client, attempt, fresh=fresh, settings=settings)


def cancel(session: Session, key: UUID) -> MissionView:
    with session.begin():
        row = repo.get(session, key, lock=True)
        repo.cancel(session, row)
        return view(row)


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
                if reason == "invalid_routing_decision":
                    node = "route"
                    # Never serialize a damaged decision back into the failure response.
                    row.report = {}
                if reason.startswith("catalogue_"):
                    node = "inspect" if state.get("pending") else "search"
                failures.append(Failure(attempt=attempt, node=node, reason=reason).model_dump())
            row.report = row.report | _summary(state) | {"failures": failures}
            if status == "failed":
                repo.clear(session, spec.id)
        return view(row)


def _publication_time(session: Session) -> datetime:
    return session.scalar(select(func.clock_timestamp()))


def _publish(session, spec, attempt, state, images=None):
    with session.begin():
        row = repo.get(session, spec.id, lock=True)
        repo.check(session, row, attempt)
        # Profile and linked viewings are intentionally read only at publication.
        current = profile_repository.state(session, write=True)
        profile = profile_service.snapshot(session, current)
        ids = {int(key) for key in state["accepted"]}
        seen = prediction_repository.logged_ids(session, ids)
        suppressed = schedule_repository.suppressed(session, ids, row.scheduled_for is not None)
        row.report = (
            row.report
            | _rank(
                spec,
                state,
                profile,
                seen,
                spec.observations,
                _publication_time(session),
                suppressed,
                images,
            )
            | {"failures": row.report.get("failures", [])}
        )
        prediction_service.freeze_shortlist(
            session, row.report["results"], spec.observations, profile
        )
        repo.check(session, row, attempt)
        row.status = "completed"
        row.reason = None if row.report["results"] else "no_verified_matches"
        row.completed_at = func.clock_timestamp()
        repo.clear(session, spec.id)
        session.flush()
        return view(row)


def execute_claim(
    session: Session,
    spec: MissionCreate,
    client: TmdbClient,
    attempt: int,
    *,
    fresh: bool = True,
    settings: Settings | None = None,
) -> MissionView:
    config = {"configurable": {"thread_id": str(spec.id)}, "recursion_limit": 32}
    state = {}

    def reserve():
        repo.reserve_call(session, spec.id, attempt)

    try:
        spec = mission_routing.resolve(session, spec, attempt, settings)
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
        images = {}
        if any(f.get("poster_path") for f in state.get("films", [])):
            try:
                images = client.image_config(before_call=reserve)
            except repo.Stopped as exc:
                if str(exc) != "catalogue_budget":
                    raise
        return _publish(session, spec, attempt, state, images)
    except CatalogueError as exc:
        return _save_progress(session, spec, attempt, state, "retryable", f"catalogue_{exc.status}")
    except repo.SchedulePaused:
        return _save_progress(session, spec, attempt, state, "retryable", "schedule_paused")
    except repo.Stopped as exc:
        return _save_progress(session, spec, attempt, state, "failed", str(exc))
    except psycopg.Error:
        return _save_progress(session, spec, attempt, state, "retryable", "checkpoint_unavailable")
