"""Try to leak labels, hide missing data or manufacture a model win."""

from datetime import UTC, datetime, timedelta
from statistics import fmean

import pytest
from fastapi.testclient import TestClient

from app.config.database import Settings
from app.intelligence import ridge
from app.main import create_app
from app.schemas.ridge_schema import FrozenOutcome, sample_rows

PREVIEW = "/evaluations/ridge/preview"


@pytest.fixture(scope="module")
def api():
    with TestClient(create_app(Settings(database_url=None, tmdb_read_access_token=None))) as client:
        yield client


def run(api, rows):
    return api.post(PREVIEW, json={"rows": rows}).raise_for_status().json()


def test_ridge_reproduces_offline_example_and_paired_influence(api):
    data = api.get("/openapi.json").json()["components"]["schemas"]["RidgePreview"]["examples"][0]
    result = run(api, data["rows"])
    assert result["paired_count"] == 8 and result["paired_raw_mae"] == 1
    assert result["paired_calibrated_mae"] == pytest.approx(1.0711393869)
    assert result["paired_ridge_mae"] == pytest.approx(0.6397077929)
    assert result["rows"][-1]["error_delta"] > 0
    deltas = [r["error_delta"] for r in result["rows"]]
    reduced = [fmean(deltas[:i] + deltas[i + 1 :]) for i in range(len(deltas))]
    assert result["leave_one_error_out_range"] == pytest.approx([min(reduced), max(reduced)])
    assert result["zero_shot_count"] == 0 and result["zero_shot_mae"] is None
    assert result == run(api, data["rows"][::-1])
    assert api.get("/evaluations/ridge").status_code == 503


def test_target_feedback_cannot_change_its_own_profile_or_training_features(api):
    rows = sample_rows()
    before = run(api, rows)["rows"][0]
    rows[0]["rating"] = 1
    rows[0]["answers"]["pacing"]["choices"] = ["fast"]
    after = run(api, rows)["rows"][0]
    for field in ("fit", "coverage", "ridge", "calibrated", "ridge_train_count"):
        assert after[field] == before[field]
    assert after["ridge_error"] != before["ridge_error"]


def test_training_title_cannot_supply_its_own_preference(api):
    rows = sample_rows()
    for item in rows[1:]:
        item["answers"] = {}
    report = run(api, rows)
    assert report["rows"][0]["ridge_skip"] == "missing_fit"
    # In all other folds row 101 is the only signal. It has no fit when scoring itself.
    assert report["rows"][1]["ridge_train_count"] == 6


def test_fold_scaler_never_sees_test_film_or_outcome_fields(api, monkeypatch):
    seen = []
    original = ridge.StandardScaler.fit

    def observe(self, x, *args, **kwargs):
        seen.append(x)
        return original(self, x, *args, **kwargs)

    monkeypatch.setattr(ridge.StandardScaler, "fit", observe)
    rows = sample_rows()
    rows[0]["audience"] = 10
    run(api, rows)
    assert len(seen) == 8
    assert len(seen[0]) == 7 and all(len(x) == 3 and x[0] != 10 for x in seen[0])
    assert any(x[0] == 10 for x in seen[-1])


@pytest.mark.parametrize(
    "bad",
    [
        {"review": "I gave the held-out film a 10"},
        {"fit": 1},
        {"profile": {"pacing": "fast"}},
        {"predicted_at": "2020-01-01T00:00:00Z"},
        {"rating": True},
        {"features": {"pacing": {"level": "slow", "label": 8}}},
        {"answers": {"future_preference": {"choices": ["slow"]}}},
        {"answers": {"pacing": {"choices": ["slow", "fast"]}}},
    ],
)
def test_refuses_leaked_fields_and_invalid_signals(api, bad):
    rows = sample_rows()
    rows[0].update(bad)
    assert api.post(PREVIEW, json={"rows": rows}).status_code == 422


def test_missing_features_zero_fit_and_only_comparable_targets(api):
    rows = sample_rows()
    rows[-1]["features"] = {}
    rows[2]["rating"] = None
    result = run(api, rows)
    assert result["skipped"] == {"103": "missing_rating"}
    assert result["rows"][-1]["ridge_skip"] == "missing_fit"
    assert result["rows"][1]["fit"] == 0 and result["rows"][1]["ridge"] is not None
    assert result["raw_count"] == 7 and result["paired_count"] == 6
    paired = [x for x in result["rows"] if x["ridge"] is not None]
    assert result["paired_calibrated_mae"] == pytest.approx(
        fmean(x["calibrated_error"] for x in paired)
    )
    assert api.post(PREVIEW, json={"rows": rows + [rows[0]]}).status_code == 422
    assert run(api, [])["mean_error_delta"] is None
    assert run(api, rows[:4])["ridge_count"] == 0


def test_constant_ratings_constant_fit_and_mismatched_profile(api):
    rows = sample_rows()
    constant = run(api, [row | {"rating": 9} for row in rows])
    assert constant["ridge_mae"] == pytest.approx(0)
    assert any("No variation" in w for w in constant["warnings"])
    flat = run(api, [row | {"features": rows[0]["features"]} for row in rows])
    assert flat["ridge_count"] == 0 and flat["rows"][0]["ridge_skip"] == "no_fit_variation"
    # A linear model can learn a reversed slope. Similar errors do not identify valid taste.
    reversed_rows = [row | {"answers": {"pacing": {"choices": ["fast"]}}} for row in rows]
    reversed_report = run(api, reversed_rows)
    assert reversed_report["rows"][0]["fit"] == 0
    assert reversed_report["ridge_mae"] == pytest.approx(run(api, rows)["ridge_mae"])
    assert any("inconclusive" in w for w in reversed_report["warnings"])


def dated(i, delay=2):
    instant = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=i)
    return FrozenOutcome(
        tmdb_id=i,
        predicted_at=instant,
        watched_at=instant + timedelta(hours=1),
        recorded_at=instant + timedelta(hours=delay),
        status="finished",
        rating=4 + i / 2,
        audience=4 + i / 3,
        fit=i % 2,
        coverage=0.2,
        scorer_version="1",
        rules_version="1",
    )


def test_recording_boundary_and_incompatible_versions():
    rows = [dated(i) for i in range(1, 6)]
    report = ridge.experiment(rows + [dated(6, 24), dated(7), dated(8)], prospective=True)
    seventh = report.rows[6]
    assert seventh.ridge_train_count == seventh.train_count == 5
    assert seventh.ridge == pytest.approx(
        ridge.experiment(rows + [dated(7)], prospective=True).rows[-1].ridge
    )
    assert report.rows[7].ridge_train_count == 7
    rows[0].rules_version = "later"
    check = ridge.experiment(rows + [dated(7)], prospective=True)
    assert check.rows[0].ridge_skip == "version_mismatch"
    assert check.rows[-1].ridge_train_count == 4 and check.rows[-1].ridge is None
    with pytest.raises(ValueError):
        ridge.experiment(rows, prospective=False)
    with pytest.raises(ValueError):
        ridge.experiment(rows + [rows[0]], prospective=True)
