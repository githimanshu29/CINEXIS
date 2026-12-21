"""A relative recognition signal, independent of personal fit and reception."""

from statistics import median

from app.schemas.mission_schema import Film, Nomination, Recognition

VERSION = "hidden-gems-1"


def compare(film: Film, pool: list[Film]) -> Recognition | None:
    counts = {f.tmdb_id: f.votes for f in pool if f.votes is not None}
    if film.votes is None or counts.get(film.tmdb_id) != film.votes or len(counts) < 3:
        return None
    return Recognition(
        votes=film.votes, median_votes=median(counts.values()), pool_size=len(counts)
    )


def propose(film: Film, comparison: Recognition | None) -> Nomination | None:
    if comparison is None or comparison.votes >= comparison.median_votes:
        return None
    return Nomination(tmdb_id=film.tmdb_id, evidence=[f"{film.tmdb_id}/votes/{comparison.votes}"])
