"""Protocol v1. Refit on each cutoff, never promote a model into discovery."""

from collections.abc import Sequence
from dataclasses import dataclass
from statistics import fmean
from uuid import UUID

import sklearn
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.intelligence import baselines
from app.intelligence.scoring import SCORER_VERSION, score
from app.memory.profile import build_profile, extract
from app.schemas.evaluation_schema import RatingPair
from app.schemas.profile_schema import TasteProfile
from app.schemas.ridge_schema import FirstWatch, Fold, FrozenOutcome, RidgeReport
from app.schemas.scoring_schema import Candidate
from app.services.check_in import validate_answer

VERSION = "rating-1"
ALPHA = 1.0
MIN_TRAIN = 5
FEATURES = ["audience", "fit", "coverage"]


@dataclass(frozen=True)
class Sample:
    audience: float
    fit: float | None
    coverage: float
    skip: str | None = None

    def vector(self) -> list[float]:
        if self.fit is None or self.skip:
            raise ValueError("Missing or incompatible fit")
        return [self.audience, self.fit, self.coverage]


def _observations(rows: Sequence[FirstWatch]):
    signals = {}
    for film in rows:
        evidence = []
        for question, answer in film.answers.items():
            validated = validate_answer("finished", question, answer)
            evidence.extend(
                extract(UUID(int=film.tmdb_id), question, validated, revision=1, updated_at=None)
            )
        signals[film.tmdb_id] = evidence
    return signals


def _sample(row, training, signals) -> Sample:
    if isinstance(row, FrozenOutcome):
        # Those values were computed before the first viewing. Never consult today's profile.
        compatible = (
            row.scorer_version == SCORER_VERSION
            and row.rules_version == TasteProfile.model_fields["rules_version"].default
        )
        return Sample(
            row.audience, row.fit, row.coverage, None if compatible else "version_mismatch"
        )

    # Outer training never contains the target. Also remove this training film's own feedback.
    profile = build_profile(
        (
            item
            for other in training
            if other.tmdb_id != row.tmdb_id
            for item in signals[other.tmdb_id]
        ),
        {},
        None,
    )
    scored = score(Candidate(tmdb_id=row.tmdb_id, features=row.features), profile)
    return Sample(row.audience, scored.fit, scored.coverage)


def _fit(target: Sample, pairs: list[tuple[Sample, float]]) -> tuple[float | None, str | None]:
    if target.skip or target.fit is None:
        return None, target.skip or "missing_fit"
    if len(pairs) < MIN_TRAIN:
        return None, "warmup"
    if len({s.fit for s, _ in pairs}) == 1:
        return None, "no_fit_variation"
    model = make_pipeline(StandardScaler(), Ridge(alpha=ALPHA, solver="svd"))
    model.fit([s.vector() for s, _ in pairs], [rating for _, rating in pairs])
    forecast = float(model.predict([target.vector()])[0])
    return min(10.0, max(1.0, forecast)), None


def _mean(values):
    return fmean(values) if values else None


def experiment(
    rows: Sequence[FirstWatch] | Sequence[FrozenOutcome], *, prospective: bool
) -> RidgeReport:
    expected = FrozenOutcome if prospective else FirstWatch
    if not all(isinstance(r, expected) for r in rows):
        raise ValueError("Wrong cohort for evaluation protocol")
    by_id = {r.tmdb_id: r for r in rows}
    if len(by_id) != len(rows):
        raise ValueError("Repeated film in evaluation")
    signals = {} if prospective else _observations(rows)
    # Only the rating and audience columns reach the retrospective audience model.
    baseline_rows = (
        rows
        if prospective
        else [RatingPair(tmdb_id=r.tmdb_id, rating=r.rating, audience=r.audience) for r in rows]
    )
    base = baselines.evaluate(baseline_rows, prospective=prospective)
    eligible = [by_id[item.tmdb_id] for item in base.rows]
    results = []
    for item in base.rows:
        target = by_id[item.tmdb_id]
        training = baselines.training_for(eligible, target)
        test_sample = _sample(target, training, signals)
        pairs = []
        for row in training:
            sample = _sample(row, training, signals)
            if sample.fit is not None and not sample.skip:
                pairs.append((sample, row.rating))
        estimate, skip = _fit(test_sample, pairs)
        error = None if estimate is None else abs(estimate - item.actual)
        delta = (
            None
            if error is None or item.calibrated_error is None
            else error - item.calibrated_error
        )
        results.append(
            Fold(
                **item.model_dump(),
                fit=test_sample.fit,
                coverage=test_sample.coverage,
                ridge_train_count=len(pairs),
                ridge=estimate,
                ridge_skip=skip,
                ridge_error=error,
                error_delta=delta,
            )
        )

    paired = [r for r in results if r.error_delta is not None]
    calibrated = [r.calibrated_error for r in results if r.calibrated_error is not None]
    ridge = [r.ridge_error for r in results if r.ridge_error is not None]
    deltas = [r.error_delta for r in paired]
    sensitivity = None
    warnings = list(base.warnings)
    if len(deltas) > 1:
        # Drop a scored error at a time. This is a sensitivity check, not a refitted interval.
        total = sum(deltas)
        sensitivity = (
            (total - max(deltas)) / (len(deltas) - 1),
            (total - min(deltas)) / (len(deltas) - 1),
        )
        if sensitivity[0] <= 0 <= sensitivity[1]:
            warnings.append("Removing one paired error can erase or reverse the apparent lead.")
    if len(paired) < 20:
        warnings.append("Insufficient paired evidence. Treat small differences as inconclusive.")
    if any(r.ridge_train_count < r.train_count for r in results):
        warnings.append("Ridge uses complete compatible rows. Training cohorts can differ.")
    if prospective:
        warnings.append(
            "Replayed from frozen inputs. Dates and pre-watch provenance depend on honest logging."
        )
    warnings.append(
        "Overlapping training sets. No independence assumption or automatic deployment."
    )
    return RidgeReport(
        protocol=base.protocol,
        version=VERSION,
        sklearn_version=sklearn.__version__,
        features=FEATURES,
        alpha=ALPHA,
        warmup=MIN_TRAIN,
        total=base.total,
        skipped=base.skipped,
        raw_count=base.raw_count,
        raw_mae=base.raw_mae,
        calibrated_count=len(calibrated),
        calibrated_mae=_mean(calibrated),
        ridge_count=len(ridge),
        ridge_mae=_mean(ridge),
        paired_count=len(paired),
        paired_raw_mae=_mean([r.raw_error for r in paired]),
        paired_calibrated_mae=_mean([r.calibrated_error for r in paired]),
        paired_ridge_mae=_mean([r.ridge_error for r in paired]),
        mean_error_delta=_mean(deltas),
        leave_one_error_out_range=sensitivity,
        rows=results,
        warnings=warnings,
    )
