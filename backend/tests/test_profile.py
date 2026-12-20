"""The same pure rules drive a saved profile and the no-database playground."""

import pytest
from fastapi.testclient import TestClient

from app.config.database import Settings
from app.main import create_app
from app.services.check_in import suggest_question


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(Settings(database_url=None, tmdb_read_access_token=None))) as api:
        yield api


def sample(status="finished", **answers):
    return {
        "status": status,
        "answers": {q: {"choices": [v]} if isinstance(v, str) else v for q, v in answers.items()},
    }


def preview(client, *viewings):
    response = client.post("/profile/preview", json={"viewings": list(viewings)})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["version"] is None
    return result["preferences"]


def test_no_database_playground_and_empty_profile(client):
    assert client.get("/profile").status_code == 503
    assert client.delete("/preferences/pacing").status_code == 503
    empty = preview(client)
    assert len(empty) == 5
    assert all(row["preferred"] is None and not row["evidence"] for row in empty.values())
    assert preview(client, sample(reaction="loved", rewatch="no")) == empty
    assert preview(client, sample("stopped", stopped_reason="interrupted")) == empty
    assert preview(client, sample(liked="characters", disliked="acting")) == empty


def test_short_check_in_selects_relevant_question():
    assert suggest_question("finished", {"reaction": ["liked"], "liked": ["pacing"]}) == "pacing"
    assert (
        suggest_question("finished", {"reaction": ["liked"], "liked": ["tension"]})
        == "psychological_tension"
    )
    assert (
        suggest_question(
            "finished", {"reaction": ["liked"], "liked": ["pacing"], "pacing": ["fast"]}
        )
        is None
    )


def test_general_praise_cannot_choose_a_pace(client):
    row = preview(client, sample(liked="pacing"))["pacing"]
    assert row["status"] == "unknown"
    assert row["preferred"] is None and row["supporting_views"] == 0
    assert row["evidence"][0]["direction"] == "unclear"


def test_count_viewings_not_clues(client):
    first = sample(liked="pacing", disliked="pacing", pacing="slow")
    row = preview(client, first)["pacing"]
    assert row["evidence_count"] == row["supporting_views"] == 1
    assert len(row["evidence"]) == 3 and row["status"] == "provisional"
    second = sample(pacing="slow")
    row = preview(client, first, second)["pacing"]
    assert row["status"] == "consistent" and row["preferred"] == "slow"
    assert row["supporting_views"] == 2


def test_conflict_stays_visible_regardless_of_order(client):
    a, b = sample(pacing="slow"), sample(pacing="fast")
    for entries in [(a, b), (b, a)]:
        row = preview(client, *entries)["pacing"]
        assert row["preferred"] is None and row["has_contradiction"]
        assert row["status"] == "conflicted" and row["evidence_count"] == 2
        assert {e["choice"] for e in row["evidence"]} == {"slow", "fast"}


def test_stopping_for_pace_is_not_a_request_for_fast_films(client):
    stopped = sample("stopped", stopped_reason="too_slow")
    row = preview(client, stopped)["pacing"]
    assert row["preferred"] is None and row["evidence"][0]["direction"] == "against"
    assert preview(client, stopped, sample(pacing="slow"))["pacing"]["has_contradiction"]


@pytest.mark.parametrize(
    ("choices", "impact", "expected"),
    [
        (["ambiguous"], "helped", "open"),
        (["ambiguous"], "hurt", None),
        (["ambiguous"], None, None),
        (["ambiguous"], "mixed", None),
        (["ambiguous", "satisfying"], "helped", None),
        (["predictable", "satisfying"], "helped", None),
        (["confusing"], "hurt", None),
    ],
)
def test_only_clear_ambiguity_impact_can_support_open_endings(client, choices, impact, expected):
    row = preview(client, sample(ending={"choices": choices, "impact": impact}))["ending_ambiguity"]
    assert row["preferred"] == expected


def test_every_dimension_accepts_specific_feedback(client):
    choices = {
        "pacing": "fast",
        "narrative_complexity": "layered",
        "psychological_tension": "gentle",
        "emotional_intensity": "intense",
        "ending_ambiguity": "partly_open",
    }
    rows = preview(client, sample(**choices))
    assert {dim: p["preferred"] for dim, p in rows.items()} == choices
    assert preview(client, sample(pacing="depends"))["pacing"]["preferred"] is None


@pytest.mark.parametrize(
    "viewing",
    [
        sample("stopped", ending_ambiguity="open"),
        sample("watching", ending="predictable"),
        sample(pacing="intense"),
        sample(pacing={"choices": ["fast", "slow"]}),
        sample(narrative_complexity={"choices": ["complex"], "impact": "hurt"}),
        sample(unknown_question="test"),
    ],
)
def test_preview_uses_real_answer_rules(client, viewing):
    assert client.post("/profile/preview", json={"viewings": [viewing]}).status_code == 422


def test_sample_does_not_leak_to_next_request(client):
    assert preview(client, sample(pacing="slow"))["pacing"]["preferred"] == "slow"
    assert preview(client)["pacing"]["preferred"] is None
    assert client.post("/profile/preview", json={"viewings": [sample()] * 51}).status_code == 422
