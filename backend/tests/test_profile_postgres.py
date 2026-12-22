"""Each test owns its profile, including its forget boundaries and revisions."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.config.database import Settings
from app.main import create_app

pytestmark = pytest.mark.postgres


@pytest.fixture
def api(isolated_api):
    return isolated_api


def start(api, status="finished"):
    result = api.post("/viewings", json={"title": "Synthetic film", "status": status})
    assert result.status_code == 200
    return "/viewings/" + result.json()["id"]


def profile(api):
    response = api.get("/profile")
    assert response.status_code == 200
    return response.json()


def test_edit_replay_and_delete_are_idempotent(api):
    path = start(api)
    answer = path + "/answers/pacing"
    before = profile(api)
    assert before["version"] == 0
    assert api.put(answer, json={"choices": ["slow"]}).status_code == 200
    saved = profile(api)
    assert saved["version"] == 1
    assert api.put(answer, json={"choices": ["slow"]}).status_code == 200
    assert profile(api) == saved
    assert api.put(answer, json={"choices": ["fast"]}).status_code == 200
    revised = profile(api)
    assert revised["version"] == 2
    pacing = revised["preferences"]["pacing"]
    assert pacing["preferred"] == "fast"
    assert len(pacing["evidence"]) == 1
    assert pacing["evidence"][0]["revision"] == 2
    assert pacing["evidence"][0]["viewing_id"] == path.split("/")[-1]
    assert api.delete(answer).json()["answers"] == []
    assert api.delete(answer).status_code == 200
    assert profile(api)["version"] == 3
    assert profile(api)["preferences"] == before["preferences"]
    assert api.get(path).json()["answers"] == []


def test_explicit_preference_does_not_erase_contradictions(api):
    for choice in ["fast", "slow", "fast"]:
        path = start(api)
        api.put(path + "/answers/pacing", json={"choices": [choice]}).raise_for_status()
    original = profile(api)
    assert original["preferences"]["pacing"]["status"] == "conflicted"
    url = "/preferences/pacing"
    response = api.patch(url, json={"choice": "fast"})
    assert response.status_code == 200
    result = response.json()
    pacing = result["preferences"]["pacing"]
    assert pacing["status"] == "explicit" and pacing["has_contradiction"]
    assert (pacing["supporting_views"], pacing["opposing_views"]) == (2, 1)
    assert api.patch(url, json={"choice": "fast"}).json() == result
    assert api.patch(url, json={"choice": "intense"}).status_code == 422
    assert api.patch(url, json={}).status_code == 422
    assert profile(api) == result
    cleared = api.patch(url, json={"choice": None}).json()
    assert cleared["preferences"] == original["preferences"]
    assert cleared == profile(api)


def test_forget_one_dimension_is_durable_but_allows_fresh_observations(api):
    path = start(api)
    api.put(path + "/answers/liked", json={"choices": ["pacing", "tension"]}).raise_for_status()
    api.put(path + "/answers/pacing", json={"choices": ["fast"]}).raise_for_status()
    api.patch("/preferences/pacing", json={"choice": "slow"}).raise_for_status()
    forgotten = api.delete("/preferences/pacing").json()
    assert api.delete("/preferences/pacing").json() == forgotten
    assert forgotten["preferences"]["pacing"]["evidence"] == []
    assert forgotten["preferences"]["pacing"]["preferred"] is None
    assert forgotten["preferences"]["psychological_tension"]["evidence_count"] == 1
    assert len(api.get(path).json()["answers"]) == 2
    api.put(path + "/answers/liked", json={"choices": ["pacing", "emotion"]}).raise_for_status()
    assert profile(api)["preferences"]["pacing"]["status"] == "unknown"
    assert profile(api)["preferences"]["emotional_intensity"]["evidence_count"] == 1
    # Replay in another application process uses the same durable boundary.
    with TestClient(
        create_app(
            Settings(database_url=api.app.state.engine.url.render_as_string(hide_password=False))
        )
    ) as fresh:
        assert profile(fresh) == profile(api)
        api.put(start(api) + "/answers/pacing", json={"choices": ["steady"]}).raise_for_status()
        updated = profile(fresh)["preferences"]["pacing"]
        assert updated["preferred"] == "steady" and updated["evidence_count"] == 1


def test_stale_edits_and_failed_writes_preserve_version(api):
    path = start(api, "stopped")
    assert (
        api.put(path + "/answers/ending_ambiguity", json={"choices": ["open"]}).status_code == 422
    )
    assert api.delete(f"/viewings/{uuid4()}/answers/pacing").status_code == 404
    assert (
        api.patch("/preferences/pacing?expected_version=0", json={"choice": "fast"}).status_code
        == 200
    )
    assert (
        api.put(path + "/answers/pacing?expected_version=0", json={"choices": ["slow"]}).status_code
        == 409
    )
    assert api.delete(path + "/answers/pacing?expected_version=0").status_code == 409
    assert api.delete("/preferences/pacing?expected_version=0").status_code == 409
    assert profile(api)["version"] == 1
    assert api.get(path).json()["answers"] == []


def test_concurrent_edits_with_same_version_do_not_both_win(api):
    def change(choice):
        return api.patch(
            "/preferences/pacing?expected_version=0", json={"choice": choice}
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(change, ["slow", "fast"])) == [200, 409]
    assert profile(api)["version"] == 1


def test_personal_answers_stay_out_of_preview_and_ratings_are_not_feature_votes(api):
    view = api.post(
        "/viewings", json={"title": "Sample", "rating": 10, "status": "finished"}
    ).json()
    url = "/viewings/" + view["id"] + "/answers/"
    api.put(url + "midpoint", json={"choices": ["confused"], "impact": "helped"}).raise_for_status()
    api.put(url + "ending", json={"choices": ["confusing"], "impact": "hurt"}).raise_for_status()
    profile_before = profile(api)
    assert all(p["evidence_count"] == 0 for p in profile_before["preferences"].values())
    payload = {"viewings": [{"status": "finished", "answers": {"pacing": {"choices": ["steady"]}}}]}
    assert (
        api.post("/profile/preview", json=payload).json()["preferences"]["pacing"]["preferred"]
        == "steady"
    )
    assert profile(api) == profile_before


def test_profile_sources_include_only_retained_viewings_and_no_private_cues(api):
    a = start(api)
    b = start(api)
    other = start(api)
    for path in (a, b, other):
        api.put(
            path + "/answers/moment",
            json={"choices": ["curious"], "scene_cue": "DO-NOT-EXPOSE", "minute": 42},
        ).raise_for_status()
    api.put(a + "/answers/liked", json={"choices": ["pacing", "tension"]}).raise_for_status()
    api.put(a + "/answers/pacing", json={"choices": ["slow"]}).raise_for_status()
    api.put(b + "/answers/pacing", json={"choices": ["fast"]}).raise_for_status()
    before = profile(api)
    first, second = a.split("/")[-1], b.split("/")[-1]
    assert set(before["sources"]) == {first, second}
    assert before["preferences"]["pacing"]["evidence_count"] == 2
    assert before["sources"][first] == {
        "title": "Synthetic film",
        "tmdb_id": None,
        "recorded_at": api.get(a).json()["recorded_at"],
        "watched_at": None,
    }
    assert "DO-NOT-EXPOSE" not in str(before)
    correction = (
        api.patch("/preferences/pacing?expected_version=6", json={"choice": "steady"})
        .raise_for_status()
        .json()
    )
    assert (
        correction["sources"] == before["sources"]
        and correction["preferences"]["pacing"]["has_contradiction"]
    )
    assert api.delete("/preferences/pacing?expected_version=6").status_code == 409
    forgotten = api.delete("/preferences/pacing?expected_version=7").raise_for_status().json()
    assert forgotten == profile(api) and forgotten["forgotten_through"] == {"pacing": 7}
    assert set(forgotten["sources"]) == {first}  # a still contributes tension
    assert len(api.get(b).json()["answers"]) == 2
    assert (
        api.delete("/preferences/psychological_tension?expected_version=8").json()["sources"] == {}
    )
    assert (
        "sources"
        not in api.post("/profile/preview", json={"viewings": []}).raise_for_status().json()
    )
