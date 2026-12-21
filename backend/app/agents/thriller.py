"""One deterministic specialist. It can propose evidence, never execute an arbitrary action."""

from app.schemas.mission_schema import Film, Nomination

VERSION = "thriller-1"
INVESTIGATION = frozenset(
    {
        "investigation",
        "murder investigation",
        "police investigation",
        "criminal investigation",
        "detective",
        "private detective",
        "private investigator",
        "investigative journalism",
    }
)


def propose(film: Film, *, investigate: bool) -> Nomination | None:
    if not film.thriller:
        return None
    refs = [f"{film.tmdb_id}/genre/53"]
    if investigate:
        for key, name in sorted(film.keywords.items()):
            if name in INVESTIGATION:
                refs.append(f"{film.tmdb_id}/keyword/{key}")
                break
        else:
            return None
    return Nomination(tmdb_id=film.tmdb_id, evidence=refs)
