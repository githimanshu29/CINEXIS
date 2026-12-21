"""The ledger is real PostgreSQL. All provider I/O is replaced with synthetic replies."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config.database import Settings
from app.llm.providers import Reply
from app.main import create_app
from app.models.gateway_model import Attempt
from app.repositories import gateway_repository as ledger
from app.schemas.gateway_schema import Usage
from app.services import gateway_service as gateway

pytestmark = pytest.mark.postgres
ROUTE = "/gateway/route"
BODY = {"use_model": True, "provider": "gemini"}


@pytest.fixture
def live_stub(isolated_api, monkeypatch):
    config = Settings(
        _env_file=None,
        database_url=isolated_api.app.state.engine.url.render_as_string(hide_password=False),
        gemini_api_key="fake-key",
        gemini_free_only=True,
        groq_api_key="fake-key",
        groq_free_only=True,
        llm_max_attempts=2,
        llm_daily_limit=1,
        llm_minute_limit=1,
    )
    isolated_api.app.state.settings = config
    calls = []

    async def stub(provider, key, prompt, answer, *, transport):
        assert transport is None
        calls.append(provider)
        return Reply("success", Usage(input_tokens=5), answer)

    monkeypatch.setattr(gateway, "invoke", stub)
    return isolated_api, calls


def test_parallel_callers_share_one_slot_across_restarts(live_stub):
    client, calls = live_stub

    def run(_):
        return client.post(ROUTE, json=BODY).raise_for_status().json()

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(run, range(12)))
    assert calls == ["gemini"]
    assert sum(r["mode"] == "live" for r in results) == 1
    assert sum(r["skipped"].get("gemini") == "quota_exhausted" for r in results) == 11
    with TestClient(create_app(client.app.state.settings)) as fresh:
        assert fresh.post(ROUTE, json=BODY).json()["skipped"] == {"gemini": "quota_exhausted"}
    with Session(client.app.state.engine) as session:
        row = session.scalars(select(Attempt)).one()
        assert row.input_tokens == 5 and row.output_tokens is None
        assert row.outcome == "success"
        assert "fake-key" not in str(vars(row)) and "detective" not in str(vars(row))
    assert client.get("/profile").json()["version"] == 0


def test_unfinished_reservation_counts_and_expires(live_stub):
    client, calls = live_stub
    engine = client.app.state.engine
    policy = gateway.status(client.app.state.settings, engine)[0]
    assert ledger.reserve(engine, policy, uuid4(), "auto") is None
    assert client.post(ROUTE, json=BODY).json()["attempts"] == []
    with Session(engine) as session, session.begin():
        session.execute(
            update(Attempt).values(reserved_at=func.clock_timestamp() - timedelta(hours=25))
        )
    assert client.post(ROUTE, json=BODY).json()["mode"] == "live"
    assert calls == ["gemini"]


def test_retry_budget_and_shared_cooldown(live_stub, monkeypatch):
    client, calls = live_stub
    client.app.state.settings.llm_daily_limit = 5
    client.app.state.settings.llm_minute_limit = 5

    async def limited(provider, *args, **kwargs):
        calls.append(provider)
        if provider == "gemini":
            return Reply("rate_limited", Usage(), retry_after=90)
        return Reply("unavailable", Usage())

    monkeypatch.setattr(gateway, "invoke", limited)
    result = client.post(ROUTE, json={"use_model": True}).json()
    assert [row["reason"] for row in result["attempts"]] == ["auto", "fallback"]
    assert result["mode"] == "degraded"
    assert client.post(ROUTE, json=BODY).json()["skipped"] == {"gemini": "cooldown"}
    assert calls == ["gemini", "groq"]


@pytest.mark.parametrize("outcome", ["refused", "invalid_response", "rejected", "unavailable"])
def test_refusals_never_hop_and_retry_requires_new_reservation(live_stub, monkeypatch, outcome):
    client, calls = live_stub

    async def failed(provider, *args, **kwargs):
        calls.append(provider)
        return Reply(outcome, Usage())

    monkeypatch.setattr(gateway, "invoke", failed)
    body = BODY if outcome == "unavailable" else {"use_model": True}
    result = client.post(ROUTE, json=body).json()
    assert calls == ["gemini"] and result["mode"] == "degraded"
    if outcome == "unavailable":
        assert result["skipped"] == {"gemini": "quota_exhausted"}


def test_ledger_failure_and_privacy_bypass(live_stub, monkeypatch):
    client, calls = live_stub

    def fail(*args):
        raise SQLAlchemyError("unsafe diagnostic")

    monkeypatch.setattr(ledger, "reserve", fail)
    result = client.post(ROUTE, json=BODY).json()
    assert result["reason"] == "ledger_unavailable" and "unsafe" not in str(result)
    for case in ["exact_filter", "private_context"]:
        assert client.post(ROUTE, json=BODY | {"case": case}).json()["mode"] == "local"
    assert not calls
