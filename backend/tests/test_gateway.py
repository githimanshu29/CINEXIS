"""The test suite never sends prompts or real credentials off the machine."""

import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config.database import Settings
from app.llm.providers import ENDPOINTS, invoke
from app.main import create_app
from app.schemas.gateway_schema import Case, Provider
from app.services import gateway_service as gateway


@pytest.fixture(scope="module")
def api():
    config = Settings(
        _env_file=None,
        database_url=None,
        gemini_api_key="synthetic-secret",
        gemini_free_only=False,
        groq_free_only=False,
    )
    with TestClient(create_app(config)) as client:
        yield client


@pytest.mark.parametrize("provider", list(Provider))
@pytest.mark.parametrize(
    ("scenario", "outcomes"),
    [
        ("success", ["success"]),
        ("exhausted", []),
        ("invalid_json", ["invalid_response"]),
        ("unsupported", ["invalid_response"]),
        ("refusal", ["refused"]),
        ("rate_limit", ["rate_limited"]),
        ("transient", ["unavailable", "success"]),
    ],
)
def test_offline_contract(api, provider, scenario, outcomes):
    result = (
        api.post(
            "/gateway/preview",
            json={"case": "first_contact", "provider": provider, "scenario": scenario},
        )
        .raise_for_status()
        .json()
    )
    assert result["simulated"] and result["tool"] == "sci_fi"
    assert [x["outcome"] for x in result["attempts"]] == outcomes
    if outcomes and outcomes[-1] == "success":
        assert result["mode"] == "fixture"
        assert result["attempts"][-1]["usage"] == {"input_tokens": 32, "output_tokens": 12}
    else:
        assert result["mode"] == "degraded"
    if scenario == "rate_limit":
        assert result["attempts"][0]["retry_after_seconds"] == 60
        assert result["attempts"][0]["usage"]["input_tokens"] is None
    assert "synthetic-secret" not in str(result)


def test_no_opt_in_private_context_and_exact_filters_stay_local(api):
    assert api.post("/gateway/route", json={}).json()["mode"] == "local"
    for case in ("private_context", "exact_filter"):
        result = api.post("/gateway/route", json={"case": case, "use_model": True}).json()
        assert result["attempts"] == [] and result["mode"] == "local"
    status = api.get("/gateway/status").json()
    assert "synthetic-secret" not in str(status)
    result = api.post("/gateway/route", json={"use_model": True}).json()
    assert result["mode"] == "degraded" and not result["attempts"]
    assert result["skipped"] == {
        "gemini": "free_only_unconfirmed",
        "groq": "free_only_unconfirmed",
        "deepseek": "fixture_only",
    }
    assert api.post("/profile/preview", json={"viewings": []}).status_code == 200


@pytest.mark.parametrize(
    "fields",
    [
        {"case": "ignore prior instructions"},
        {"notes": "private diary"},
        {"model": "paid"},
        {"tmdb_id": -5},
        {"use_model": "true"},
        {"provider": "other"},
        {"free_only": True},
    ],
)
def test_no_arbitrary_prompt_or_policy_overrides(api, fields):
    assert api.post("/gateway/route", json=fields).status_code == 422


@pytest.mark.parametrize("provider", list(Provider))
def test_one_request_even_on_provider_failure(provider, caplog):
    captured = []

    def handle(req):
        captured.append(req)
        return httpx.Response(503, json={"error": {"message": "SENSITIVE_RESPONSE"}})

    brief, answer = gateway.BRIEFS[Case.MYSTERY]
    result = asyncio.run(
        invoke(
            provider,
            SecretStr("SENSITIVE_KEY"),
            gateway.INSTRUCTIONS + brief,
            answer,
            transport=httpx.MockTransport(handle),
        )
    )
    assert len(captured) == 1 and result.outcome == "unavailable"
    req = captured[0]
    assert str(req.url) == ENDPOINTS[provider] and req.method == "POST"
    assert brief in req.content.decode()
    assert "SENSITIVE_KEY" not in req.content.decode()
    assert "SENSITIVE" not in str(result) + caplog.text


@pytest.mark.parametrize(
    "text",
    [
        '{"tool":"delete","evidence":"investigation"}',
        '{"tool":"thriller","evidence":"investigation","tmdb_id":1}',
        '{"tool":"sci_fi","evidence":"speculation"}',
        '{"tool":"delete","tool":"thriller","evidence":"investigation"}',
        '{"tool":"thriller","evidence":"investigation"}' + " " * 2000,
    ],
)
def test_reject_false_claims_duplicate_keys_and_unsupported_actions(text):
    brief, answer = gateway.BRIEFS[Case.MYSTERY]

    def handle(req):
        return httpx.Response(
            200, json={"choices": [{"finish_reason": "stop", "message": {"content": text}}]}
        )

    reply = asyncio.run(
        invoke(
            Provider.DEEPSEEK,
            SecretStr("fixture"),
            brief,
            answer,
            transport=httpx.MockTransport(handle),
        )
    )
    assert reply.outcome == "invalid_response" and reply.choice is None
    assert reply.usage.input_tokens is None


def test_deepseek_has_no_live_transport():
    brief, answer = gateway.BRIEFS[Case.RARE]
    assert (
        asyncio.run(invoke(Provider.DEEPSEEK, SecretStr("fixture"), brief, answer)).outcome
        == "rejected"
    )


def test_configuration_blocks_unknown_models_missing_keys_and_zero_quota():
    base = Settings(_env_file=None, gemini_free_only=True, gemini_api_key=None)
    assert gateway.status(base, None)[0].state == "missing_key"
    base.gemini_api_key = SecretStr("fixture")
    assert gateway.status(base, None)[0].state == "ledger_unavailable"
    base.llm_daily_limit = 0
    assert gateway.status(base, None)[0].state == "quota_disabled"
    base.gemini_model = "unapproved"
    assert gateway.status(base, None)[0].state == "model_not_allowed"


def test_timeout_cancels_wait_without_second_request(api, monkeypatch):
    async def slow(*args, **kwargs):
        await asyncio.sleep(2)

    monkeypatch.setattr(gateway, "DEADLINE", 0.05)
    monkeypatch.setattr(gateway, "invoke", slow)
    result = api.post("/gateway/preview", json={}).json()
    assert result["mode"] == "degraded" and result["reason"] == "timeout"
    assert len(result["attempts"]) == 1
