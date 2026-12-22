"""Week 10 full-loop and replay tests. All writes target isolated schemas."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session
from test_missions_postgres import count, detail, page, wire
from test_schedule_postgres import configure, due, tick

from app.repositories.mission_repository import checkpoints
from app.services import prediction_service

pytestmark = pytest.mark.postgres
BODY = {
    "observations": [{"tmdb_id": 301, "audience": 7, "features": {"pacing": {"level": "slow"}}}]
}


@pytest.fixture
def system(isolated_api):
    with Session(isolated_api.app.state.engine) as session, checkpoints(session) as saver:
        saver.setup()
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if request.url.path.endswith("discover/movie"):
            return page(301, 302)
        return detail(int(request.url.path.split("/")[-1]))

    provider = wire(isolated_api, handler)
    try:
        yield isolated_api, provider, calls
    finally:
        provider.close()


def mission(api, **changes):
    data = api.post("/missions", json=BODY | changes).raise_for_status().json()
    return "/missions/" + data["id"]


def shown(api, path):
    return (
        api.post(path + "/events", json={"tmdb_id": 301, "kind": "shown", "position": 2})
        .raise_for_status()
        .json()
    )


def watch(api, **changes):
    return (
        api.post(
            "/viewings",
            json={"tmdb_id": 301, "status": "finished", "watched_at": datetime.now(UTC).isoformat()}
            | changes,
        )
        .raise_for_status()
        .json()
    )


@pytest.mark.parametrize("scheduled", [False, True])
def test_full_discovery_loop_keeps_notes_out_of_profile(system, scheduled):
    api, provider, calls = system
    if scheduled:
        configure(api, enabled=True, mission=BODY)
        due(api)
        path = "/missions/" + str(tick(api, provider).id)
    else:
        path = mission(api)
    url = path + "/diary"
    first, second = api.get(url).raise_for_status().json()["entries"]
    assert (
        first["events"] == []
        and first["viewing"] is None
        and first["first_prediction"]["audience"] == 7
    )
    assert first["first_prediction"]["fit"] is None and second["first_prediction"] is None
    assert api.get("/predictions/302").status_code == 404
    assert api.put(url + "/301", json={"revision": 0, "knew_before": False}).status_code == 409
    receipt = shown(api, path)
    assert shown(api, path) == receipt and receipt["position"] == 2 and first["rank"] == 1
    assert (
        api.post(
            path + "/events", json={"tmdb_id": 301, "kind": "shown", "position": 1}
        ).status_code
        == 409
    )
    api.post(path + "/events", json={"tmdb_id": 301, "kind": "saved"}).raise_for_status()
    api.post(path + "/events", json={"tmdb_id": 302, "kind": "ignored"}).raise_for_status()
    api.put(url + "/301", json={"revision": 0, "knew_before": False}).raise_for_status()
    viewing = watch(api, status="watching")
    assert "first_prediction" not in viewing
    location = "/viewings/" + viewing["id"]
    patch = {"revision": 1, "status": "finished", "rating": 8.5}
    edited = api.patch(location, json=patch).raise_for_status().json()
    assert edited["recorded_at"] == viewing["recorded_at"] and edited["revision"] == 2
    assert edited == api.patch(location, json=patch).json()
    api.put(location + "/answers/pacing", json={"choices": ["slow"]}).raise_for_status()
    note = {
        "revision": 1,
        "viewing_id": viewing["id"],
        "knew_before": False,
        "surprise": "better",
        "mismatch": "quieter opening",
        "reaction": "PRIVATE-DIARY-ONLY",
    }
    result = api.put(url + "/301", json=note).raise_for_status().json()
    assert api.put(url + "/301", json=note).json() == result
    entry = result["entries"][0]
    assert entry["viewing"]["rating"] == 8.5 and entry["revision"] == 2
    assert entry["first_prediction"] == first["first_prediction"]
    assert api.get("/profile").json()["version"] == 1
    assert api.get("/evaluations/ridge").json()["rows"][0]["actual"] == 8.5
    again = api.get(
        mission(api, observations=[{"tmdb_id": 302, "features": {"pacing": {"level": "slow"}}}])
    ).json()
    assert again["results"][0]["fit"] == 1 and again["rejected"]["301"] == "already_logged"
    assert "PRIVATE-DIARY-ONLY" not in str(
        [calls, again, api.get(path).json(), api.get("/profile").json()]
    )
    assert api.patch(location, json={"revision": 2, "rating": 7}).status_code == 200
    assert api.get(url).json()["entries"][0]["viewing"]["rating"] == 7
    assert api.put(url + "/301", json=note | {"reaction": "overwrite"}).status_code == 409
    cleared = api.put(url + "/301", json={"revision": 2}).raise_for_status().json()["entries"][0]
    assert cleared["reaction"] is None and cleared["viewing"] is None
    assert api.get(location).status_code == 200
    stats = api.get("/activity/daily").json()
    assert stats["ignored"] == stats["shown"] == stats["saved"] == 1


def test_publication_crash_rolls_back_predictions_before_restart(system, monkeypatch):
    api, _, calls = system
    key = str(uuid4())
    original = prediction_service.freeze_shortlist

    def crash(session, *args):
        original(session, *args)
        assert session.scalar(text("SELECT count(*) FROM predictions")) == 1
        raise RuntimeError("crash after prediction flush")

    with monkeypatch.context() as patch:
        patch.setattr(prediction_service, "freeze_shortlist", crash)
        with pytest.raises(RuntimeError, match="crash after"):
            mission(api, id=key)
    path = "/missions/" + key
    assert api.get("/predictions/301").status_code == 404
    assert api.get(path + "/diary").status_code == 409 and count(api, key) > 0
    with api.app.state.engine.begin() as conn:
        conn.execute(text("UPDATE missions SET deadline=now()-interval '1 second'"))
    saved = api.post(path + "/resume").raise_for_status().json()
    assert saved["status"] == "completed" and count(api, key) == 0
    assert api.post(path + "/resume").json() == saved
    assert len(calls) == 3 and api.get("/evaluations/audience").json()["total"] == 1


def test_temporary_fit_does_not_replace_first_prediction(system):
    api, _, _ = system
    api.patch("/preferences/pacing", json={"choice": "fast"}).raise_for_status()
    path = mission(
        api,
        context={
            "preferences": {"pacing": "slow"},
            "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        },
    )
    first = api.get(path + "/diary").json()["entries"][0]
    assert first["fit"] == 1 and first["first_prediction"]["fit"] == 0
    mission(api, observations=[{"tmdb_id": 301, "audience": 1}])
    assert api.get("/predictions/301").json() == first["first_prediction"]


def test_attribution_is_unique_and_rejects_backdating(system):
    api, _, _ = system
    paths = [mission(api), mission(api)]
    for path in paths:
        shown(api, path)
    other = watch(api, tmdb_id=302)
    url = paths[0] + "/diary/301"
    assert api.put(url, json={"revision": 0, "viewing_id": other["id"]}).status_code == 409
    first = watch(api, watched_at="2001-01-01T00:00:00Z")
    assert api.put(url, json={"revision": 0, "viewing_id": first["id"]}).status_code == 409
    latest = watch(api)

    def link(path):
        return api.put(
            path + "/diary/301", json={"revision": 0, "viewing_id": latest["id"]}
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(link, paths)) == [200, 409]
    assert (
        api.patch(
            "/viewings/" + latest["id"], json={"revision": 1, "watched_at": "1999-01-01T00:00:00Z"}
        ).status_code
        == 409
    )
    assert api.get("/evaluations/ridge").json()["skipped"] == {"301": "invalid_chronology"}


def test_status_change_requires_review_of_incompatible_answers(system):
    api, _, _ = system
    item = watch(api, status="stopped")
    url = "/viewings/" + item["id"]
    api.put(url + "/answers/stopped_reason", json={"choices": ["interrupted"]}).raise_for_status()
    body = {"revision": 1, "status": "watching"}
    blocked = api.patch(url, json=body)
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == {
        "code": "incompatible_answers",
        "questions": ["stopped_reason"],
        "profile_version": 1,
    }
    assert api.get(url).json()["status"] == "stopped"
    api.put(
        url + "/answers/opening", json={"choices": ["confused"], "impact": "helped"}
    ).raise_for_status()
    stale = api.patch(url, json=body | {"discard_incompatible_at_version": 1})
    assert stale.status_code == 409
    assert stale.json()["detail"]["profile_version"] == 2
    resumed = (
        api.patch(url, json=body | {"discard_incompatible_at_version": 2}).raise_for_status().json()
    )
    assert resumed["status"] == "watching" and [a["question_id"] for a in resumed["answers"]] == [
        "opening"
    ]
    assert api.get("/profile").json()["version"] == 3
    assert api.patch(url, json={"revision": 1, "rating": 2}).status_code == 409
    clock = resumed["outcome_updated_at"]
    closed = api.patch(url, json={"revision": 2, "check_in_dismissed": True}).json()
    assert closed["suggested_question_id"] is None and closed["remaining_questions"] == []
    assert closed["outcome_updated_at"] == clock
    assert api.patch(url, json={"revision": 3, "check_in_dismissed": False}).json()[
        "remaining_questions"
    ]


def test_edited_rating_cannot_enter_earlier_fold(system):
    api, _, _ = system
    mission(api, observations=[{"tmdb_id": 301, "audience": 7}])
    first = watch(api, rating=3)
    mission(api, observations=[{"tmdb_id": 302, "audience": 6}])
    watch(api, tmdb_id=302, rating=6)
    assert api.get("/evaluations/audience").json()["rows"][1]["train_count"] == 1
    url = "/viewings/" + first["id"]
    api.patch(url, json={"revision": 1, "rating": 9}).raise_for_status()
    for method in ("audience", "ridge"):
        rows = api.get("/evaluations/" + method).json()["rows"]
        assert rows[0]["actual"] == 9 and rows[1]["train_count"] == 0
    api.patch(url, json={"revision": 2, "rating": None}).raise_for_status()
    assert api.get("/evaluations/audience").json()["skipped"]["301"] == "missing_rating"


def test_malformed_feedback_cannot_become_a_learning_signal(system):
    api, _, _ = system
    path = mission(api)
    url = path + "/diary/301"
    for body in (
        {"revision": 0, "reaction": "not watched"},
        {"revision": 0, "knew_before": "yes"},
        {"revision": 0, "rating": 10},
        {"revision": 0, "viewing_id": str(uuid4()), "reaction": "a\0b"},
    ):
        assert api.put(url, json=body).status_code == 422
    for body in (
        {"revision": 1},
        {"status": "finished"},
        {"revision": 1, "rating": 8.1},
        {"revision": 1, "status": None},
        {"revision": 1, "tmdb_id": 301},
        {"revision": True, "rating": 8},
    ):
        assert api.patch("/viewings/" + str(uuid4()), json=body).status_code == 422
    for body in (
        {"tmdb_id": 301, "kind": "saved", "position": 1},
        {"tmdb_id": 301, "kind": "shown", "position": 0},
    ):
        assert api.post(path + "/events", json=body).status_code == 422
    assert api.get("/profile").json()["version"] == 0
