"""Deterministic policy and public response checks. All films and votes are fictional."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.agents import hidden_gems, sci_fi
from app.config.database import Settings
from app.main import create_app
from app.schemas.mission_schema import Nomination
from app.services.discovery_catalogue import FixtureCatalogue

ALL = ["thriller", "sci_fi", "hidden_gems"]
PATH = "/missions/preview"
HISTORY = {"viewings": [{"status": "finished", "answers": {"pacing": {"choices": ["slow"]}}}]}


@pytest.fixture(scope="module")
def api():
    with TestClient(create_app(Settings(database_url=None, tmdb_read_access_token=None))) as client:
        yield client


def run(client, **body):
    return client.post(PATH, json=body).raise_for_status().json()


def test_three_nominations_one_score_and_no_extra_knowledge(api):
    first = run(api, agents=ALL, history=HISTORY, max_runtime=120)
    assert set(first["specialist_versions"]) == set(ALL)
    assert [r["tmdb_id"] for r in first["results"]] == [301, 302, 304, 305]
    film = first["results"][0]
    assert film["contributors"] == {
        "thriller": ["301/genre/53"],
        "sci_fi": ["301/genre/878", "301/keyword/21"],
        "hidden_gems": ["301/votes/12"],
    }
    assert film["recognition"] == {
        "votes": 12,
        "pool_size": 4,
        "median_votes": 200,
        "reference": "inspected_matches_with_positive_votes",
    }
    assert film["sci_fi_signals"] == {"speculation": ["time travel"]}
    single = run(api, agents=["thriller"], history=HISTORY)["results"][0]
    assert film["fit"] == single["fit"] == 1
    assert film["contributions"] == single["contributions"]
    assert len(film["contributions"]) == 1
    term = film["contributions"][0]
    assert term["dimension"] == "pacing" and term["weighted_match"] == term["weight"] == 0.5
    assert "sources" not in term and "viewing_id" not in str(first)
    assert len(film["skipped"]) == 4 and film["coverage"] == 0.2
    assert (
        run(api, agents=ALL[::-1], history=HISTORY, max_runtime=120)["results"] == first["results"]
    )
    assert {r["tmdb_id"] for r in run(api, agents=ALL, seen=[301], exclude=[302])["results"]} == {
        303,
        304,
        305,
    }


@pytest.mark.parametrize(
    ("focus", "key", "tag"),
    [
        ("speculation", 301, "time travel"),
        ("spectacle", 303, "alien invasion"),
        ("relationships", 304, "friendship"),
        ("world_building", 304, "dystopia"),
    ],
)
def test_focus_is_hard_even_with_other_nominations(api, focus, key, tag):
    result = run(api, agents=ALL, sci_fi_focus=focus)
    assert [r["tmdb_id"] for r in result["results"]] == [key]
    assert result["results"][0]["sci_fi_signals"] == {focus: [tag]}
    assert result["results"][0]["fit"] is None
    assert run(api, agents=ALL, sci_fi_focus=focus, exclude=[key])["results"] == []


def test_investigation_remains_required_across_agents(api):
    result = run(api, agents=ALL, intent="investigation")
    assert [r["tmdb_id"] for r in result["results"]] == [301, 302]
    assert result["rejected"]["305"] == "missing_investigation_evidence"
    result = run(api, agents=ALL, year_to=1900)
    assert result["specialist_versions"] == {} and result["selected_agents"] == sorted(ALL)


@pytest.mark.parametrize(
    "bad",
    [
        {"agents": []},
        {"agents": ["thriller", "thriller"]},
        {"agents": ["bogus"]},
        {"agents": ["sci_fi"], "intent": "filters"},
        {"agents": ["sci_fi"], "intent": "investigation"},
        {"intent": "specialists"},
        {"sci_fi_focus": "speculation"},
        {"context": {"preferences": {"pacing": "slow"}, "expires_at": "2030-01-01T00:00:00"}},
        {"context": {"preferences": {"pacing": "unknown"}, "expires_at": "2030-01-01T00:00:00Z"}},
        {"context": {"preferences": {}, "expires_at": "2030-01-01T00:00:00Z"}},
        {"context": {"preferences": {"pacing": "slow"}}},
    ],
)
def test_reject_conflicting_requests_and_invalid_context(api, bad):
    assert api.post(PATH, json=bad).status_code == 422


@pytest.mark.parametrize(
    "bad",
    [
        Nomination(tmdb_id=999, evidence=["301/genre/878", "301/keyword/21"]),
        Nomination(tmdb_id=301, evidence=["301/genre/878", "304/keyword/23"]),
        {"tmdb_id": True, "evidence": ["301/genre/878"]},
    ],
)
def test_forged_sci_fi_evidence_isolated(api, monkeypatch, bad):
    monkeypatch.setattr(sci_fi, "propose", lambda *args: bad)
    result = run(api, agents=ALL)
    assert set(result["results"][0]["contributors"]) == {"thriller", "hidden_gems"}
    assert 999 not in {r["tmdb_id"] for r in result["results"]}
    assert run(api, agents=ALL, sci_fi_focus="speculation")["results"] == []


def test_failing_policy_cannot_mutate_reference_or_leak_errors(api, monkeypatch):
    def crash(film, focus):
        film.thriller = False
        raise ValueError("private message")

    monkeypatch.setattr(sci_fi, "propose", crash)
    result = run(api, agents=ALL)
    assert "private message" not in str(result)
    assert set(result["results"][0]["contributors"]) == {"thriller", "hidden_gems"}
    assert any(step["action"] == "specialist_failed" for step in result["trace"])


def test_hidden_gems_abstains_on_small_tied_or_missing_samples(api, monkeypatch):
    assert run(api, agents=["hidden_gems"], exclude=[303, 304, 305])["results"] == []
    films = FixtureCatalogue.films
    for key in films:
        monkeypatch.setitem(
            films, key, films[key].model_copy(update={"votes": None if key == 301 else 10})
        )
    result = run(api, agents=["hidden_gems"])
    assert result["results"] == []
    assert result["rejected"]["301"] == "insufficient_vote_evidence"
    assert result["rejected"]["302"] == "not_below_median"
    monkeypatch.setattr(
        hidden_gems,
        "propose",
        lambda f, c: Nomination(tmdb_id=f.tmdb_id, evidence=[f"{f.tmdb_id}/votes/10"]),
    )
    assert run(api, agents=["hidden_gems"])["results"] == []


def test_temporary_pace_reverses_ranking_without_changing_history(api):
    now = datetime.now(UTC)
    body = {"agents": ALL, "history": HISTORY}

    def with_expiry(delta):
        return run(
            api,
            **body,
            context={"preferences": {"pacing": "fast"}, "expires_at": (now + delta).isoformat()},
        )

    active = with_expiry(timedelta(hours=2))
    assert active["context_status"] == "active"
    top = active["results"][0]
    assert top["tmdb_id"] == 302 and top["fit"] == 1
    assert top["contributions"][0]["preference_status"] == "temporary"
    assert "temporary" in top["explanation"]
    expired = with_expiry(timedelta(hours=-2))
    assert expired["context_status"] == "expired"
    assert expired["results"] == run(api, **body)["results"]
    assert expired["results"][0]["tmdb_id"] == 301
