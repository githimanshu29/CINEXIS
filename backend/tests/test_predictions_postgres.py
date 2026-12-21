from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Event

import httpx2
import pytest
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.models.movie_model import Movie
from app.models.prediction_model import Prediction
from app.services.tmdb import TmdbClient, get_catalogue

pytestmark = pytest.mark.postgres
SLOW = {"features": {"pacing": {"level": "slow"}}}


@pytest.fixture
def api(isolated_api):
    def handle(request):
        key = int(request.url.path.split("/")[-1])
        return httpx2.Response(200, json={"id": key if key != 99 else 100, "title": "Rain"})

    provider = TmdbClient(SecretStr("mock"), transport=httpx2.MockTransport(handle))
    isolated_api.app.dependency_overrides[get_catalogue] = lambda: provider
    try:
        yield isolated_api
    finally:
        provider.close()


def test_pre_watch_freeze_does_not_replay_answers(api):
    view = api.post("/viewings", json={"title": "Synthetic", "status": "finished"}).json()
    path = "/viewings/" + view["id"] + "/answers/pacing"
    api.put(path, json={"choices": ["slow"]}).raise_for_status()
    pool = {"candidates": [{"tmdb_id": 301, **SLOW}]}
    shortlist = api.post("/shortlists", json=pool).json()
    assert shortlist["profile_version"] == 1
    assert shortlist["results"][0]["contributions"][0]["sources"][0]["viewing_id"] == view["id"]
    url = "/predictions/301"
    assert api.put(url + "?expected_version=0", json=SLOW).status_code == 409
    assert api.get(url).status_code == 404
    saved = api.put(url + "?expected_version=1", json=SLOW).raise_for_status().json()
    assert saved["fit"] == 1 and saved["profile_version"] == 1
    assert view["id"] not in str(saved)
    api.delete(path).raise_for_status()
    assert api.post("/shortlists", json=pool).json()["results"][0]["fit"] is None
    assert api.get(url).json() == saved
    assert api.put(url, json=SLOW).json() == saved
    assert api.put(url, json=SLOW | {"audience": 8}).status_code == 409
    api.patch("/preferences/pacing", json={"choice": "fast"}).raise_for_status()
    new = api.post("/shortlists", json=pool).json()["results"][0]
    assert new["fit"] == 0 and new["contributions"][0]["sources"] == []
    api.post("/viewings", json={"tmdb_id": 301, "status": "watching"}).raise_for_status()
    assert api.post("/shortlists", json=pool).json()["excluded"] == {"301": "already_logged"}
    assert api.put(url, json=SLOW).json() == saved


def test_no_fake_id_no_post_watch_forecast_no_empty_freeze(api):
    assert api.put("/predictions/99", json={"audience": 7}).status_code == 502
    assert api.put("/predictions/10", json=SLOW).status_code == 409
    with Session(api.app.state.engine) as session:
        assert session.get(Movie, 10) is None
    api.post("/viewings", json={"tmdb_id": 10, "status": "stopped"}).raise_for_status()
    assert api.put("/predictions/10", json={"audience": 7}).status_code == 409
    assert api.get("/evaluations/audience").json()["total"] == 0


def test_prospective_report_earliest_log_and_chronology(api):
    def log(i, **kwargs):
        api.post(
            "/viewings", json={"tmdb_id": i, "status": "finished", "rating": i + 1, **kwargs}
        ).raise_for_status()

    for i in range(1, 9):
        api.put(f"/predictions/{i}", json={"audience": i}).raise_for_status()
        if i <= 4:
            log(i, watched_at=datetime.now(UTC).isoformat())
        if i == 5:
            log(i, status="stopped")
            log(i, watched_at=datetime.now(UTC).isoformat())
        if i == 6:
            log(i, watched_at="1900-01-01T00:00:00Z")
        if i == 7:
            log(i)
    result = api.get("/evaluations/audience").raise_for_status().json()
    assert result["skipped"] == {
        "5": "unfinished",
        "6": "invalid_chronology",
        "7": "missing_watch_time",
        "8": "no_viewing",
    }
    assert [r["train_count"] for r in result["rows"]] == [0, 1, 2, 3]
    assert result["raw_count"] == 4 and result["paired_count"] == 1
    assert result["paired_calibrated_mae"] == 0


def test_simultaneous_predictions_cannot_replace_the_winner(api):
    def put(value):
        return api.put("/predictions/42", json={"audience": value})

    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(put, [3, 9]))
    assert sorted(r.status_code for r in replies) == [200, 409]
    assert api.get("/predictions/42").json() == next(
        r.json() for r in replies if r.status_code == 200
    )


def test_same_prediction_parallel_retries_are_one_observation(api):
    def submit(_):
        return api.put("/predictions/111", json={"audience": 8}).raise_for_status().json()

    with ThreadPoolExecutor(max_workers=4) as pool:
        forecasts = list(pool.map(submit, range(8)))
    assert forecasts == [forecasts[0]] * 8
    with Session(api.app.state.engine) as session:
        assert session.get(Prediction, 111).features == {}
    assert api.get("/evaluations/audience").json()["total"] == 1
    assert api.get("/profile").json()["version"] == 0


def test_viewing_during_catalogue_lookup_blocks_late_prediction(api):
    provider = api.app.dependency_overrides[get_catalogue]()
    looking, release = Event(), Event()
    get = provider.get

    def delayed(path, **params):
        if not looking.is_set():
            looking.set()
            assert release.wait(10)
        return get(path, **params)

    provider.get = delayed
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(api.put, "/predictions/52", json={"audience": 7})
        try:
            assert looking.wait(10)
            api.post("/viewings", json={"tmdb_id": 52, "status": "finished"}).raise_for_status()
        finally:
            release.set()
        assert future.result().status_code == 409
    assert api.get("/predictions/52").status_code == 404


def test_ridge_replays_frozen_inputs_without_rebuilding_from_today(api):
    assert api.get("/evaluations/ridge").raise_for_status().json()["raw_count"] == 0
    api.patch("/preferences/pacing", json={"choice": "slow"}).raise_for_status()
    for i in range(1, 9):
        pace = "slow" if i % 2 else "fast"
        body = {"audience": i + 1, "features": {"pacing": {"level": pace}}}
        api.put(f"/predictions/{i}", json=body).raise_for_status()
        if i == 8:
            continue
        if i == 7:
            api.post("/viewings", json={"tmdb_id": i, "status": "stopped"}).raise_for_status()
        api.post(
            "/viewings",
            json={
                "tmdb_id": i,
                "status": "finished",
                "rating": i + 2,
                "watched_at": datetime.now(UTC).isoformat(),
            },
        ).raise_for_status()
    result = api.get("/evaluations/ridge").raise_for_status().json()
    assert result["protocol"] == "as_of_prediction"
    assert result["skipped"] == {"7": "unfinished", "8": "no_viewing"}
    assert [r["ridge_train_count"] for r in result["rows"]] == list(range(6))
    assert result["paired_count"] == 1 and result["rows"][-1]["fit"] == 0
    assert result["rows"][-1]["ridge"] is not None
    api.patch("/preferences/pacing", json={"choice": "fast"}).raise_for_status()
    assert api.get("/evaluations/ridge").json() == result
    assert api.get("/evaluations/audience").json()["raw_mae"] == result["raw_mae"]
