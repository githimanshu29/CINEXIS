"""Version 1 gives all five dimensions equal importance and skips missing inputs."""

from math import fsum

from app.memory.dimensions import DIMENSIONS
from app.schemas.profile_schema import Dimension, TasteProfile
from app.schemas.scoring_schema import Candidate, Contribution, Pool, ScoredMovie, Shortlist, Source

SCORER_VERSION = "1"
RELIABILITY = {"explicit": 1.0, "consistent": 1.0, "provisional": 0.5}


def score(
    film: Candidate, profile: TasteProfile, *, context: dict[Dimension, str] | None = None
) -> ScoredMovie:
    terms = []
    skipped = {}
    for dim, (_, levels) in DIMENSIONS.items():
        pref = profile.preferences[dim]
        observation = film.features.get(dim)
        temporary = context is not None and dim in context
        preferred = context[dim] if temporary else pref.preferred
        if preferred is None:
            skipped[dim] = pref.status
            continue
        if observation is None:
            skipped[dim] = "missing_feature"
            continue
        reliability = 1.0 if temporary else RELIABILITY[pref.status]
        weight = reliability * observation.reliability
        if weight == 0:
            skipped[dim] = "unreliable_feature"
            continue
        gap = abs(levels.index(preferred) - levels.index(observation.level))
        match = 1 - gap / (len(levels) - 1)
        # An explicit correction is the source, even when earlier answers disagree.
        sources = (
            []
            if temporary or pref.status == "explicit"
            else [
                Source(viewing_id=e.viewing_id, question_id=e.question_id, revision=e.revision)
                for e in pref.evidence
                if e.direction == "for" and e.choice == pref.preferred
            ]
        )
        terms.append(
            Contribution(
                dimension=dim,
                preference_status="temporary" if temporary else pref.status,
                has_contradiction=False if temporary else pref.has_contradiction,
                sources=sources,
                preference_reliability=reliability,
                film_reliability=observation.reliability,
                weight=weight,
                compatibility=match,
                weighted_match=weight * match,
            )
        )

    total = fsum(term.weight for term in terms)
    fit = fsum(term.weighted_match for term in terms) / total if total else None
    if fit is None:
        basis = "audience" if film.audience is not None else "unscored"
        reason = "Insufficient personal evidence. " + (
            "Audience rating only."
            if film.audience is not None
            else "No audience rating available."
        )
    else:
        basis = "personal"
        best = max(terms, key=lambda term: term.weighted_match)
        worst = max(terms, key=lambda term: term.weight - term.weighted_match)
        reason = f"Compared {len(terms)} of {len(DIMENSIONS)} dimensions."
        if best.weighted_match:
            reason += f" Strongest contribution: {best.dimension.value}."
        if worst.compatibility < 1:
            reason += f" Largest mismatch: {worst.dimension.value}."
    return ScoredMovie(
        tmdb_id=film.tmdb_id,
        audience=film.audience,
        fit=fit,
        coverage=len(terms) / len(DIMENSIONS),
        basis=basis,
        explanation=reason,
        contributions=terms,
        skipped=skipped,
    )


def _order(movie: ScoredMovie):
    if movie.fit is not None:
        return (0, -movie.fit, -movie.coverage, movie.tmdb_id)
    if movie.audience is not None:
        return (1, -movie.audience, 0, movie.tmdb_id)
    return (2, 0, 0, movie.tmdb_id)


def rank(
    data: Pool,
    profile: TasteProfile,
    seen: set[int],
    *,
    context: dict[Dimension, str] | None = None,
    languages: dict[int, str | None] | None = None,
) -> Shortlist:
    unique = {film.tmdb_id: film for film in data.candidates}
    blocked = set(data.exclude)
    excluded = {}
    results = []
    for key in sorted(unique):
        if key in blocked:
            excluded[key] = "excluded"
        elif key in seen:
            excluded[key] = "already_logged"
        else:
            results.append(score(unique[key], profile, context=context))
    ordered = sorted(results, key=_order)
    if languages:
        # Only reorder exact score/coverage ties. Unknown language earns no novelty bonus.
        remaining = list(ordered)
        represented = set()
        positions = {item.tmdb_id: n for n, item in enumerate(ordered, 1)}
        ordered = []
        while remaining and len(ordered) < data.limit:
            best = remaining[0]
            key = _order(best)[:-1]
            for option in remaining:
                if _order(option)[:-1] != key:
                    break
                language = languages.get(option.tmdb_id)
                if language and language not in represented:
                    best = option
                    break
            remaining.remove(best)
            represented.add(languages.get(best.tmdb_id))
            ordered.append(
                best.model_copy(update={"rank_before_diversity": positions[best.tmdb_id]})
            )
    return Shortlist(
        profile_version=profile.version,
        rules_version=profile.rules_version,
        scorer_version=SCORER_VERSION,
        results=ordered[: data.limit],
        excluded=excluded,
        duplicates=len(data.candidates) - len(unique),
        eligible=len(results),
    )
