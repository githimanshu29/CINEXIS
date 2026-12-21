"""Self-contained shortlist and evaluation examples. No actual catalogue calls."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.config.database import Settings
from app.intelligence.baselines import evaluate
from app.main import create_app
from app.memory.dimensions import DIMENSIONS
from app.schemas.evaluation_schema import Outcome

PREVIEW = "/shortlists/preview"
EVAL = "/evaluations/audience/preview"


@pytest.fixture(scope="module")
def api():
    with TestClient(create_app(Settings(database_url=None, tmdb_read_access_token=None))) as client:
        yield client


def example(api, name):
    return api.get("/openapi.json").json()["components"]["schemas"][name]["examples"][0]


def test_swagger_examples_and_real_contributions(api):
    payload = example(api, "PreviewPool")
    response = api.post(PREVIEW, json=payload).raise_for_status().json()
    first, second, third = response["results"]
    assert first["fit"] == pytest.approx(5 / 6)
    assert first["coverage"] == 0.4
    assert "pacing" in first["explanation"] and "acting" not in first["explanation"]
    tension, pace = first["contributions"]
    assert tension["weight"] == 0.25 and tension["weighted_match"] == 0.125
    assert pace["sources"][0]["question_id"] == "pacing"
    assert second["fit"] == 0 and second["basis"] == "personal"
    assert third["basis"] == "audience" and third["fit"] is None
    assert api.post("/shortlists", json={"candidates": []}).status_code == 503
    report = api.post(EVAL, json=example(api, "Retrospective")).json()
    assert report["paired_count"] == 4
    assert (report["paired_raw_mae"], report["paired_calibrated_mae"]) == (1, 0)


@pytest.mark.parametrize("dim", list(DIMENSIONS))
def test_ordinal_levels_and_reversing_taste(api, dim):
    levels = DIMENSIONS[dim][1]
    answers = {dim: {"choices": [levels[0]]}}
    films = [
        {"tmdb_id": i, "features": {dim: {"level": level}}} for i, level in enumerate(levels, 1)
    ]
    body = {
        "history": {"viewings": [{"status": "finished", "answers": answers}]},
        "candidates": films,
    }
    result = api.post(PREVIEW, json=body).json()["results"]
    assert [item["fit"] for item in result] == [1, 0.5, 0]
    assert result[0]["tmdb_id"] == 1
    answers[dim]["choices"] = [levels[2]]
    assert api.post(PREVIEW, json=body).json()["results"][0]["tmdb_id"] == 3


def test_order_duplicates_seen_and_explicit_exclusions(api):
    pool = {
        "history": {"viewings": []},
        "seen": [1],
        "exclude": [2],
        "candidates": [{"tmdb_id": i, "audience": 7} for i in [5, 4, 4, 2, 1, 3, 8, 7, 6]],
    }
    result = api.post(PREVIEW, json=pool).json()
    assert [x["tmdb_id"] for x in result["results"]] == [3, 4, 5, 6, 7]
    assert result["duplicates"] == 1 and result["eligible"] == 6
    assert result["excluded"] == {"1": "already_logged", "2": "excluded"}
    pool["candidates"].reverse()
    assert api.post(PREVIEW, json=pool).json() == result
    pool["candidates"].append({"tmdb_id": 4, "audience": 10})
    assert api.post(PREVIEW, json=pool).status_code == 422


def test_cold_start_zero_weight_conflict_and_independent_requests(api):
    body = example(api, "PreviewPool")
    body["candidates"] = [
        {"tmdb_id": 1, "features": {"pacing": {"level": "fast", "reliability": 0}}}
    ]

    def result():
        return api.post(PREVIEW, json=body).json()["results"][0]

    assert result()["skipped"]["pacing"] == "unreliable_feature"
    assert result()["basis"] == "unscored"
    body["candidates"][0]["features"]["pacing"]["reliability"] = 1
    body["history"]["viewings"].append(
        {"status": "finished", "answers": {"pacing": {"choices": ["fast"]}}}
    )
    assert result()["skipped"]["pacing"] == "conflicted"
    body["history"]["viewings"] = []
    assert result()["fit"] is None and result()["coverage"] == 0


@pytest.mark.parametrize(
    "bad",
    [
        {"tmdb_id": True},
        {"tmdb_id": 0},
        {"rating": 8},
        {"review": "I gave this 10"},
        {"features": {"pacing": {"level": "depends"}}},
        {"features": {"pacing": {"level": "intense"}}},
        {"features": {"pacing": {"level": "slow", "reliability": 1.1}}},
        {"features": {"pacing": {"level": "slow", "reliability": True}}},
        {"features": {"plot": {"level": "twist"}}},
        {"audience": "9"},
    ],
)
def test_reject_bad_features_and_leaked_outcomes(api, bad):
    body = {"history": {"viewings": []}, "candidates": [{"tmdb_id": 42, **bad}]}
    assert api.post(PREVIEW, json=body).status_code == 422


def test_bad_history_and_size_limits(api):
    body = {"history": {"viewings": []}, "candidates": []}
    for update in [
        {"limit": 6},
        {"candidates": [{"tmdb_id": 3}] * 51},
        {
            "history": {
                "viewings": [
                    {"status": "stopped", "answers": {"ending": {"choices": ["ambiguous"]}}}
                ]
            }
        },
    ]:
        assert api.post(PREVIEW, json=body | update).status_code == 422


def test_target_rating_cannot_change_its_own_calibration(api):
    body = example(api, "Retrospective")
    body["rows"][0]["rating"] = 1
    report = api.post(EVAL, json=body).json()
    assert report["rows"][0]["calibrated"] == 6
    assert report["rows"][0]["calibrated_error"] == 5
    body["rows"].append(body["rows"][0] | {"rating": 9})
    assert api.post(EVAL, json=body).status_code == 422


def test_constant_input_missing_ratings_and_empty_cohort(api):
    rows = [{"tmdb_id": i, "audience": 8, "rating": 9} for i in range(1, 5)]
    rows.extend(
        [
            {"tmdb_id": 5, "audience": None, "rating": 9},
            {"tmdb_id": 6, "audience": 7, "rating": None},
        ]
    )
    result = api.post(EVAL, json={"rows": rows}).json()
    assert result["skipped"] == {"5": "missing_audience", "6": "missing_rating"}
    assert result["raw_mae"] == 1 and result["paired_raw_mae"] is None
    assert all(row["calibration_skip"] == "no_audience_variation" for row in result["rows"])
    assert "No variation" in result["warnings"][-1]
    assert api.post(EVAL, json={"rows": []}).json()["raw_mae"] is None


def test_backfilled_labels_and_future_labels_are_unavailable():
    start = datetime(2026, 1, 1, tzinfo=UTC)

    def row(i, delay=2):
        t = start + timedelta(days=i)
        return Outcome(
            tmdb_id=i,
            audience=i + 2,
            rating=i + 3 if i != 4 else 1,
            status="finished",
            predicted_at=t,
            watched_at=t + timedelta(hours=1),
            recorded_at=t + timedelta(hours=delay),
        )

    with pytest.raises(ValueError):
        evaluate([row(1)], prospective=False)
    report = evaluate([row(5), row(1), row(4, 72), row(2), row(3)], prospective=True)
    assert [r.train_count for r in report.rows] == [0, 1, 2, 3, 3]
    assert report.rows[-1].calibrated == 8
    assert report.paired_count == 2
    assert report.raw_mae != report.paired_raw_mae
    assert report.paired_raw_mae == 3
