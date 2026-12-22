"""One isolated schema per scenario. A real graph and saver, zero external traffic."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event
from uuid import uuid4

import httpx2
import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from test_missions_postgres import detail, page, wire

from app.models.mission_model import Mission
from app.repositories import schedule_repository as schedules
from app.repositories.mission_repository import checkpoints
from app.services import mission_service, schedule_service

pytestmark = pytest.mark.postgres


@pytest.fixture
def api(isolated_api):
    with Session(isolated_api.app.state.engine) as session, checkpoints(session) as saver:
        saver.setup()
    return isolated_api


def configure(api, **changes):
    current = api.get("/autonomy").raise_for_status().json()
    return (
        api.put(
            "/autonomy",
            json={"revision": current["revision"], "settings": current["settings"] | changes},
        )
        .raise_for_status()
        .json()
    )


def due(api):
    with api.app.state.engine.begin() as conn:
        conn.execute(text("UPDATE discovery_schedule SET next_run_at=now()-interval '4 days'"))


def tick(api, provider):
    with Session(api.app.state.engine) as session:
        return schedule_service.tick(session, provider)


def catalog(req):
    return (
        page(301, 302)
        if req.url.path.endswith("/discover/movie")
        else detail(int(req.url.path.split("/")[-1]))
    )


def test_off_by_default_pause_catchup_and_revision(api, monkeypatch):
    clock = datetime(2026, 12, 21, 13, 0, tzinfo=UTC)
    monkeypatch.setattr(schedules, "now", lambda session: clock)
    provider = wire(api, catalog)
    assert tick(api, provider) is None
    assert api.get("/autonomy/latest").json() is None
    assert api.get("/autonomy").json()["settings"]["enabled"] is False
    first = configure(api, enabled=True, timezone="Asia/Kolkata", local_time="19:00")
    assert first["next_run_at"] == "2026-12-21T13:30:00Z"
    assert tick(api, provider) is None
    assert api.put("/autonomy", json={"revision": 0, "settings": {}}).status_code == 409
    configure(api, paused=True)
    clock += timedelta(days=3)
    assert tick(api, provider) is None
    manual = api.post("/missions", json={}).raise_for_status().json()
    assert manual["scheduled_for"] is None
    configure(api, paused=False)
    report = tick(api, provider)
    assert report.scheduled_for == datetime(2026, 12, 23, 13, 30, tzinfo=UTC)
    assert report.status == "completed" and tick(api, provider) is None
    assert api.get("/autonomy").json()["next_run_at"] == "2026-12-24T13:30:00Z"
    assert api.get("/autonomy/latest").json()["id"] == str(report.id)
    assert configure(api, enabled=False)["next_run_at"] is None
    provider.close()


def test_two_ticks_overlap_manual_with_separate_checkpoints(api):
    entered, release = Event(), Event()

    def handler(req):
        if req.url.params.get("with_original_language") == "ko":
            entered.set()
            assert release.wait(30)
        return catalog(req)

    provider = wire(api, handler)
    configure(api, enabled=True, mission={"original_language": "ko"})
    due(api)
    with ThreadPoolExecutor(max_workers=3) as pool:
        first = pool.submit(tick, api, provider)
        try:
            assert entered.wait(30)
            duplicate = pool.submit(tick, api, provider)
            manual = pool.submit(api.post, "/missions", json={"exclude": [301]})
            assert duplicate.result(timeout=15) is None
            run = manual.result(timeout=15).raise_for_status().json()
            assert [r["tmdb_id"] for r in run["results"]] == [302]
        finally:
            release.set()
        automatic = first.result()
    assert str(automatic.id) != run["id"]
    assert [m.tmdb_id for m in automatic.results] == [301, 302]
    assert api.post("/missions", json={"id": str(automatic.id)}).status_code == 409
    assert tick(api, provider) is None
    stats = api.get("/activity/daily").raise_for_status().json()
    assert stats["scheduled"] == stats["manual"] == 1
    assert stats["catalogue_calls"] == 5 and stats["attempts"] == 2
    assert stats["statuses"] == {"completed": 2} and stats["agent_runs"] == {"thriller": 2}
    assert stats["published_cards"] == 3 and stats["distinct_films"] == 2
    assert stats["shown"] == stats["dismissed"] == 0
    provider.close()


def test_pause_between_calls_resume_and_cancel_during_automatic_work(api):
    calls = []

    def handler(req):
        calls.append(req.url.path)
        if len(calls) == 1:
            configure(api, paused=True)
        if len(calls) == 4:
            key = api.get("/autonomy").json()["last_mission_id"]
            api.post(f"/missions/{key}/cancel").raise_for_status()
        return catalog(req)

    provider = wire(api, handler)
    configure(api, enabled=True)
    due(api)
    paused = tick(api, provider)
    assert paused.reason == "schedule_paused" and paused.catalogue_calls == 1
    assert tick(api, provider) is None
    assert api.post(f"/missions/{paused.id}/resume").status_code == 409
    configure(api, paused=False)
    recovered = tick(api, provider)
    assert (
        recovered.status == "completed"
        and recovered.id == paused.id
        and recovered.catalogue_calls == 3
    )
    with api.app.state.engine.begin() as conn:
        conn.execute(text("UPDATE missions SET scheduled_for=scheduled_for-interval '1 day'"))
    due(api)
    cancelled = tick(api, provider)
    assert cancelled.status == "cancelled" and len(calls) == 4 and not cancelled.results
    assert api.get("/autonomy/latest").json()["id"] == str(recovered.id)
    provider.close()


def test_retry_superseded_by_new_due_slot_and_disabled_work_retired(api, monkeypatch):
    clock = datetime(2026, 12, 21, 13, tzinfo=UTC)
    monkeypatch.setattr(schedules, "now", lambda session: clock)
    provider = wire(api, lambda req: httpx2.Response(503))
    configure(api, enabled=True)
    clock += timedelta(hours=7)
    old = tick(api, provider)
    assert old.status == "retryable"
    configure(api, paused=True)
    clock += timedelta(days=3)
    assert tick(api, provider) is None
    configure(api, paused=False)
    fresh = tick(api, provider)
    assert fresh.id != old.id and fresh.scheduled_for - old.scheduled_for == timedelta(days=3)
    assert api.get(f"/missions/{old.id}").json()["reason"] == "superseded"
    configure(api, enabled=False)
    assert api.get(f"/missions/{fresh.id}").json()["status"] == "cancelled"
    assert tick(api, provider) is None
    provider.close()


def test_scheduled_recovery_after_crash_preserves_slot_and_report(api, monkeypatch):
    provider = wire(api, catalog)
    configure(api, enabled=True)
    due(api)
    with monkeypatch.context() as patch:

        def crash(*args):
            raise RuntimeError("crash")

        patch.setattr(mission_service, "_publish", crash)
        with pytest.raises(RuntimeError, match="crash"):
            tick(api, provider)
    with api.app.state.engine.begin() as conn:
        original = conn.execute(select(Mission.id, Mission.scheduled_for)).one()
        conn.execute(text("UPDATE missions SET deadline=now()-interval '1 minute'"))
    result = tick(api, provider)
    assert (result.id, result.scheduled_for) == tuple(original)
    assert result.status == "completed" and result.attempts == 2 and result.catalogue_calls == 3
    assert tick(api, provider) is None
    assert api.get("/activity/daily").json()["published_cards"] == 2
    provider.close()


def test_exposure_is_explicit_and_event_retries_are_idempotent(api):
    provider = wire(api, catalog)
    first = api.post("/missions", json={}).json()
    path = "/missions/" + first["id"] + "/events"
    assert api.post(path, json={"tmdb_id": 999, "kind": "shown"}).status_code == 409
    assert api.post(path, json={"tmdb_id": 301, "kind": "clicked"}).status_code == 422
    assert (
        api.post(f"/missions/{uuid4()}/events", json={"tmdb_id": 301, "kind": "shown"}).status_code
        == 404
    )
    for key, kind in [(301, "shown"), (302, "dismissed")]:
        body = {"tmdb_id": key, "kind": kind}
        receipt = api.post(path, json=body).raise_for_status().json()
        assert api.post(path, json=body).json() == receipt
    configure(api, enabled=True)
    due(api)
    result = tick(api, provider)
    assert result.rejected == {301: "already_shown", 302: "dismissed"}
    manual = api.post("/missions", json={}).json()
    assert [m["tmdb_id"] for m in manual["results"]] == [301]
    stats = api.get("/activity/daily").json()
    assert stats["shown"] == stats["dismissed"] == 1
    assert api.get("/activity/daily?day=1999-01-01").json()["manual"] == 0
    provider.close()


@pytest.mark.parametrize("stale", [False, True])
def test_feed_failure_and_stale_claims_do_not_block_catalogue(api, monkeypatch, stale):
    def handler(req):
        if req.url.path.endswith("trending/movie/day"):
            assert "region" not in req.url.params
            return httpx2.Response(503)
        if req.url.path.endswith("movie/now_playing"):
            assert req.url.params["region"] == "IN"
            return page(303, 301)
        return catalog(req)

    provider = wire(api, handler)
    configure(api, enabled=True, mission={"signals_region": "IN"})
    due(api)
    if stale:
        monkeypatch.setattr(
            mission_service,
            "_publication_time",
            lambda session: datetime.now(UTC) + timedelta(days=2),
        )
    result = tick(api, provider)
    assert result.catalogue_calls == 6 and len(result.results) == 3
    trending, regional = result.signals
    assert trending.status == "unavailable" and trending.matches == []
    assert regional.status == ("stale" if stale else "available")
    assert regional.matches == ([] if stale else [301, 303])
    assert regional.region == "IN"
    provider.close()
    if not stale:
        with api.app.state.engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE missions SET report=jsonb_set(report,'{signals,1,retrieved_at}',to_jsonb(now()-interval '2 days'))"
                )
            )
        archived = api.get("/autonomy/latest").json()
        assert archived["signals"][1]["status"] == "stale"
        assert archived["signals"][1]["matches"] == []
        assert len(archived["results"]) == 3


def test_discovery_home_keeps_automatic_and_manual_separate(api):
    provider = wire(api, catalog)
    try:
        configure(api, enabled=True)
        due(api)
        auto = tick(api, provider)
        manual = (
            api.post("/missions", json={"intent": "filters", "limit": 1}).raise_for_status().json()
        )
        home = api.get("/missions/discover").raise_for_status().json()
        assert home["manual"]["id"] == manual["id"]
        assert home["scheduled"]["id"] == str(auto.id)
        api.post(
            "/missions/" + manual["id"] + "/events",
            json={"kind": "dismissed", "reason": "never_show_again", "tmdb_id": 301},
        ).raise_for_status()
        after = api.get("/missions/discover").raise_for_status().json()
        assert after["manual"]["results"] == []
        assert [c["tmdb_id"] for c in after["scheduled"]["results"]] == [302]
    finally:
        provider.close()
