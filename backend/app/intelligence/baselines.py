"""Single-variable ordinary least squares with a separate fit at each cutoff."""

from collections.abc import Sequence
from statistics import fmean, linear_regression

from app.schemas.evaluation_schema import ErrorRow, Outcome, RatingPair, Report

WARMUP = 3


def _skip(row: RatingPair) -> str | None:
    if isinstance(row, Outcome):
        if row.status is None:
            return "no_viewing"
        if row.status != "finished":
            return "unfinished"
        if row.watched_at is None:
            return "missing_watch_time"
        if row.available_at is None or not row.predicted_at < row.watched_at <= row.available_at:
            return "invalid_chronology"
    if row.rating is None:
        return "missing_rating"
    if row.audience is None:
        return "missing_audience"
    return None


def _calibrate(training: list[RatingPair], audience: float) -> tuple[float | None, str | None]:
    if len(training) < WARMUP:
        return None, "warmup"
    x = [row.audience for row in training]
    if max(x) - min(x) < 1e-8:
        return None, "no_audience_variation"
    line = linear_regression(x, [row.rating for row in training])
    prediction = line.intercept + line.slope * audience
    return min(10.0, max(1.0, prediction)), None


def training_for(eligible, target):
    # A late label stays invisible until recorded. Both rating models share this gate.
    return [
        row
        for row in eligible
        if row.tmdb_id != target.tmdb_id
        and (
            not isinstance(target, Outcome)
            or (
                isinstance(row, Outcome)
                and row.available_at is not None
                and row.available_at < target.predicted_at
            )
        )
    ]


def evaluate(rows: Sequence[RatingPair], *, prospective: bool) -> Report:
    eligible = []
    skipped = {}
    for row in sorted(rows, key=lambda item: item.tmdb_id):
        if isinstance(row, Outcome) != prospective:
            raise ValueError("Dated outcomes require the prospective protocol")
        reason = _skip(row)
        if reason:
            skipped[row.tmdb_id] = reason
        else:
            eligible.append(row)

    results = []
    for target in eligible:
        training = training_for(eligible, target)
        calibrated, reason = _calibrate(training, target.audience)
        results.append(
            ErrorRow(
                tmdb_id=target.tmdb_id,
                actual=target.rating,
                raw=target.audience,
                raw_error=abs(target.audience - target.rating),
                train_count=len(training),
                calibrated=calibrated,
                calibration_skip=reason,
                calibrated_error=abs(calibrated - target.rating)
                if calibrated is not None
                else None,
            )
        )

    paired = [r for r in results if r.calibrated is not None]
    warnings = ["Selected films only. These errors cannot establish discovery quality."]
    if not prospective:
        warnings.append(
            "Retrospective. Later ratings or current audience scores may introduce hindsight."
        )
    if not paired:
        warnings.append("Insufficient evidence for a paired comparison.")
    if results and len({r.actual for r in results}) == 1:
        warnings.append("No variation in personal ratings.")
    return Report(
        protocol="as_of_prediction" if prospective else "leave_one_film_out",
        total=len(rows),
        skipped=skipped,
        raw_count=len(results),
        raw_mae=fmean(r.raw_error for r in results) if results else None,
        paired_count=len(paired),
        paired_raw_mae=fmean(r.raw_error for r in paired) if paired else None,
        paired_calibrated_mae=fmean(r.calibrated_error for r in paired) if paired else None,
        rows=results,
        warnings=warnings,
    )
