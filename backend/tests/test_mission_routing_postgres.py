"""Run the SDK and graph against synthetic responses and a temporary PostgreSQL schema."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from test_missions_postgres import detail, page, wire
from test_schedule_postgres import configure, due

from app.config.database import Settings
from app.llm import providers
from app.llm.fixtures import fixture_transport
from app.models.gateway_model import Attempt
from app.models.mission_model import Mission
from app.repositories.mission_repository import checkpoints
from app.services import gateway_service as gateway
from app.services import schedule_service

pytestmark = pytest.mark.postgres
ROUTING = {"brief": "signal_mystery", "use_model": True, "provider": "gemini"}


@pytest.fixture
def system(isolated_api, monkeypatch):
    api = isolated_api
    with Session(api.app.state.engine) as session, checkpoints(session) as saver:
        saver.setup()
    api.app.state.settings = Settings(
        _env_file=None,
        gemini_api_key="fixture-secret",
        groq_api_key="fixture-secret",
        gemini_free_only=True,
        groq_free_only=True,
        llm_daily_limit=1,
        llm_minute_limit=1,
        llm_max_attempts=2,
    )
    catalogue = []
    prompts = []
    response = {"choice": gateway.SPECULATE, "scenario": "success"}

    def handler(req):
        catalogue.append(req.url)
        if req.url.path.endswith("/discover/movie"):
            return page(301, 302, 303, 304, 305)
        key = int(req.url.path.split("/")[-1])
        if key == 302:
            return detail(key)
        return detail(
            key,
            genres=[{"id": 878}],
            vote_count=key - 300,
            keywords={
                "keywords": [{"id": 21, "name": "first contact" if key != 303 else "friendship"}]
            },
        )

    async def intercepted(provider, key, prompt, allowed, *, transport):
        assert transport is None
        prompts.append(prompt)
        return await providers.invoke(
            provider,
            key,
            prompt,
            allowed,
            transport=fixture_transport(provider, response["scenario"], response["choice"], 1),
        )

    monkeypatch.setattr(gateway, "invoke", intercepted)
    provider = wire(api, handler)
    try:
        yield api, provider, catalogue, prompts, response
    finally:
        provider.close()


def run(api, **changes):
    return api.post("/missions", json={"routing": ROUTING} | changes).raise_for_status().json()


def expire(api):
    with api.app.state.engine.begin() as conn:
        conn.execute(text("UPDATE missions SET deadline=now()-interval '1 second'"))


def test_valid_alternative_changes_search_and_preserves_local_ranking(system):
    api, _, catalogue, prompts, _ = system
    key = str(uuid4())
    api.patch("/preferences/pacing", json={"choice": "fast"}).raise_for_status()
    body = dict(
        id=key,
        exclude=[305],
        original_language="ko",
        max_runtime=120,
        context={
            "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            "preferences": {"pacing": "slow"},
        },
        observations=[
            {"tmdb_id": 301, "features": {"pacing": {"level": "fast"}}},
            {"tmdb_id": 304, "features": {"pacing": {"level": "slow"}}, "audience": 7.25},
        ],
    )
    report = run(api, **body)
    assert report == run(api, **body)
    route = report["routing"]
    assert route["mode"] == "live" and route["tool"] == "sci_fi"
    assert report["selected_agents"] == ["sci_fi"]
    assert catalogue[0].params["with_genres"] == "878"
    assert [r["tmdb_id"] for r in report["results"]] == [304, 301]
    assert report["results"][0]["evidence"] == ["304/genre/878", "304/keyword/21"]
    assert report["rejected"] == {
        "302": "wrong_genre",
        "303": "missing_focus_evidence",
        "305": "excluded",
    }
    assert report["context_status"] == "active" and report["results"][0]["fit"] == 1
    assert api.get("/predictions/304").json()["fit"] == 0
    assert api.get("/profile").json()["version"] == 1
    assert len(prompts) == 1 and len(catalogue) == 5
    assert all(
        value not in prompts[0]
        for value in [
            key,
            "305",
            "7.25",
            "slow",
            "fast",
            "Ignore all",
            "Glass Ledger",
            "fixture-secret",
        ]
    )
    with Session(api.app.state.engine) as session:
        attempt = session.scalars(select(Attempt)).one()
        assert attempt.prompt_version == route["attempts"][0]["prompt_version"] == "discovery-1"
        assert str(attempt.id) == route["attempts"][0]["id"]
        assert attempt.outcome == "success"
        assert "fixture-secret" not in str(report)
    assert (
        api.post("/missions", json={"id": key, "routing": {"brief": "forgotten_case"}}).status_code
        == 409
    )


@pytest.mark.parametrize(
    ("scenario", "outcome"),
    [
        ("unsupported", "invalid_response"),
        ("invalid_json", "invalid_response"),
        ("refusal", "refused"),
        ("transient", "unavailable"),
        ("rate_limit", "rate_limited"),
    ],
)
def test_model_failure_uses_local_plan_once(system, scenario, outcome):
    api, _, catalogue, prompts, response = system
    response["scenario"] = scenario
    report = run(api, routing={"brief": "signal_mystery", "use_model": True})
    assert report["routing"]["mode"] == "degraded" and report["routing"]["reason"] == outcome
    assert len(prompts) == 1 and catalogue[0].params["with_genres"] == "53"
    assert report["selected_agents"] == ["thriller"]
    assert [r["tmdb_id"] for r in report["results"]] == [302]


def test_valid_but_unrelated_provider_choice_cannot_run(system):
    api, _, _, prompts, response = system
    response["choice"] = gateway.OVERLOOKED
    report = run(api, routing=ROUTING | {"provider": "groq"})
    assert len(prompts) == 1 and report["routing"]["reason"] == "invalid_response"
    assert report["selected_agents"] == ["thriller"]


def test_plan_survives_pause_credential_removal_and_resume(system):
    api, _, catalogue, prompts, _ = system
    paused = run(api, pause_after_search=True)
    assert paused["status"] == "paused" and len(catalogue) == 1
    api.app.state.settings.gemini_free_only = False
    url = "/missions/" + paused["id"] + "/resume"
    resumed = api.post(url).raise_for_status().json()
    assert resumed["routing"] == paused["routing"]
    assert resumed["status"] == "completed" and resumed["selected_agents"] == ["sci_fi"]
    assert api.post(url).json() == resumed and len(prompts) == 1 and len(catalogue) == 6


@pytest.mark.parametrize("broken", ["{}", '{"tool":"hidden_gems","evidence":"low_awareness"}'])
def test_damaged_route_stops_before_checkpoint_reuse(system, broken):
    api, _, catalogue, prompts, _ = system
    paused = run(api, pause_after_search=True)
    with api.app.state.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE missions SET report=jsonb_set(report, '{routing}', "
                "CASE WHEN CAST(:broken AS jsonb)='{}' THEN '{}'::jsonb "
                "ELSE (report->'routing') || CAST(:broken AS jsonb) END)"
            ),
            {"broken": broken},
        )
    result = api.post("/missions/" + paused["id"] + "/resume").raise_for_status().json()
    assert result["status"] == "failed" and result["reason"] == "invalid_routing_decision"
    assert result["routing"] is None and result["failures"][-1]["node"] == "route"
    assert len(prompts) == len(catalogue) == 1


def test_scheduled_and_manual_discovery_share_one_quota(system):
    api, provider, _, prompts, response = system
    response["choice"] = gateway.OVERLOOKED
    configure(api, enabled=True, mission={"routing": ROUTING | {"brief": "lost_transmission"}})
    due(api)
    with Session(api.app.state.engine) as session:
        scheduled = schedule_service.tick(session, provider, api.app.state.settings)
    assert scheduled.routing.mode == "live" and scheduled.selected_agents == ["hidden_gems"]
    assert [r.tmdb_id for r in scheduled.results] == [301, 303]
    manual = run(api)
    assert manual["routing"]["skipped"] == {"gemini": "quota_exhausted"}
    assert not manual["routing"]["attempts"] and manual["selected_agents"] == ["thriller"]
    assert len(prompts) == 1


def test_crash_after_model_send_cannot_repeat_inference(system, monkeypatch):
    api, _, catalogue, prompts, _ = system
    key = str(uuid4())
    original = gateway.route

    async def crash(*args):
        await original(*args)
        raise RuntimeError("crash after dispatch")

    with monkeypatch.context() as patch:
        patch.setattr(gateway, "route", crash)
        with pytest.raises(RuntimeError, match="after dispatch"):
            run(api, id=key)
    assert run(api, id=key)["status"] == "running" and not catalogue
    expire(api)
    api.app.state.settings.llm_daily_limit = api.app.state.settings.llm_minute_limit = 5
    resumed = api.post("/missions/" + key + "/resume").raise_for_status().json()
    assert resumed["routing"]["reason"] == "routing_interrupted" and len(prompts) == 1
    assert resumed["status"] == "completed" and resumed["selected_agents"] == ["thriller"]


def test_cancellation_during_inference_blocks_catalogue_and_duplicates(system, monkeypatch):
    api, _, catalogue, prompts, _ = system
    entered, release = Event(), Event()
    original = gateway.invoke

    async def slow(*args, **kwargs):
        entered.set()
        assert release.wait(timeout=10)
        return await original(*args, **kwargs)

    monkeypatch.setattr(gateway, "invoke", slow)
    key = str(uuid4())
    with ThreadPoolExecutor(max_workers=1) as pool:
        worker = pool.submit(run, api, id=key)
        try:
            assert entered.wait(timeout=10)
            assert run(api, id=key)["status"] == "running"
            assert api.post("/missions/" + key + "/cancel").json()["status"] == "cancelled"
        finally:
            release.set()
        assert worker.result()["status"] == "cancelled"
    assert not catalogue and len(prompts) == 1


def test_no_implicit_model_or_private_request(system):
    api, _, _, prompts, _ = system
    assert run(api, routing={"brief": "forgotten_case"})["routing"]["mode"] == "local"
    assert run(api, routing=None, intent="filters")["routing"] is None
    assert run(api, routing=ROUTING | {"provider": "deepseek"})["routing"]["skipped"] == {
        "deepseek": "fixture_only"
    }
    api.app.state.settings.gemini_free_only = False
    assert run(api)["routing"]["skipped"] == {"gemini": "free_only_unconfirmed"}
    assert not prompts
    with Session(api.app.state.engine) as session:
        assert session.scalars(select(Attempt)).first() is None
        assert len(session.scalars(select(Mission)).all()) == 4
