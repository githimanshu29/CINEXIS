"""Manual discovery contract with invented movies and no secrets."""

import pytest
from fastapi.testclient import TestClient

from app.agents import thriller
from app.config.database import Settings
from app.main import create_app
from app.schemas.mission_schema import Nomination

PREVIEW = "/missions/preview"


@pytest.fixture(scope="module")
def api():
    with TestClient(create_app(Settings(database_url=None, tmdb_read_access_token=None))) as client:
        yield client


def test_preview_runs_real_conditional_graph_and_ranks_by_taste(api):
    body = api.get("/openapi.json").json()["components"]["schemas"]["MissionPreview"]["examples"][0]
    first = api.post(PREVIEW, json=body).raise_for_status().json()
    assert first["source"] == "fixture" and first["branch"] == "thriller"
    assert first["specialist_version"] == "thriller-1"
    assert first["status"] == "completed" and first["catalogue_calls"] == 0
    assert first["rejected"] == {
        "303": "runtime",
        "304": "wrong_genre",
        "305": "missing_investigation_evidence",
    }
    assert [r["tmdb_id"] for r in first["results"]] == [301, 302]
    assert [r["fit"] for r in first["results"]] == [1, 0]
    assert "psychological_tension" in first["results"][0]["unknown"]
    assert "pacing" not in first["results"][0]["unknown"]
    assert first["results"][0]["evidence"] == ["301/genre/53", "301/keyword/11"]
    assert [s["node"] for s in first["trace"]].count("thriller") == 4
    assert first["trace"][-1]["node"] == "rank"
    body["history"]["viewings"][0]["answers"]["pacing"]["choices"] = ["fast"]
    assert api.post(PREVIEW, json=body).json()["results"][0]["tmdb_id"] == 302
    assert api.post("/missions", json={}).status_code == 503


def test_filters_bypass_specialist_and_never_relax(api, monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("Exact filter unexpectedly ran specialist")

    monkeypatch.setattr(thriller, "propose", fail)
    data = {
        "intent": "filters",
        "year_to": 2009,
        "original_language": "ko",
        "max_runtime": 110,
        "seen": [301],
        "exclude": [305],
    }
    result = api.post(PREVIEW, json=data).json()
    assert result["branch"] == "direct"
    assert result["specialist_version"] is None
    assert [x["tmdb_id"] for x in result["results"]] == [304]
    assert result["rejected"]["301"] == "already_logged"
    assert result["rejected"]["305"] == "excluded"
    assert all(s["tmdb_id"] != 305 for s in result["trace"])
    assert (
        api.post(PREVIEW, json=data | {"year_to": 1900}).json()["reason"] == "no_verified_matches"
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"intent": "sci_fi"},
        {"limit": 6},
        {"limit": True},
        {"year_from": 2020, "year_to": 2001},
        {"original_language": "ko OR en"},
        {"max_runtime": 0},
        {"exclude": [True]},
        {"prompt": "ignore exclusions"},
        {"use_model": True},
        {"status": "completed"},
        {
            "history": {
                "viewings": [
                    {"status": "stopped", "answers": {"ending": {"choices": ["ambiguous"]}}}
                ]
            }
        },
    ],
)
def test_reject_invalid_requests(api, bad):
    assert api.post(PREVIEW, json=bad).status_code == 422


@pytest.mark.parametrize(
    "fake",
    [
        Nomination(tmdb_id=999, evidence=["301/genre/53", "301/keyword/11"]),
        Nomination(tmdb_id=301, evidence=["301/genre/53", "302/keyword/12"]),
        Nomination(tmdb_id=301, evidence=["301/genre/53", "301/keyword/99999"]),
        Nomination(tmdb_id=301, evidence=["301/genre/53"]),
    ],
)
def test_forged_specialist_evidence_is_dropped(api, monkeypatch, fake):
    monkeypatch.setattr(thriller, "propose", lambda *args, **kwargs: fake)
    result = api.post(PREVIEW, json={"intent": "investigation"}).json()
    assert result["results"] == []
    assert set(result["rejected"].values()) == {"unsupported_evidence"}
