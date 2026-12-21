"""Only explicit catalogue tags can support a requested Sci-Fi focus."""

from app.schemas.mission_schema import Film, Focus, Nomination

VERSION = "sci-fi-1"
TOPICS: dict[Focus, frozenset[str]] = {
    "speculation": frozenset(
        {"time travel", "artificial intelligence", "parallel universe", "first contact"}
    ),
    "relationships": frozenset({"friendship", "love story", "family relationships"}),
    "world_building": frozenset({"dystopia", "utopia", "alien planet", "space colony"}),
    "spectacle": frozenset({"space battle", "alien invasion", "giant robot"}),
}
KEYWORDS = frozenset().union(*TOPICS.values())


def signals(film: Film, focus: Focus | None) -> dict[Focus, list[str]]:
    result = {}
    for topic, names in TOPICS.items():
        if focus and topic != focus:
            continue
        matches = sorted({name for name in film.keywords.values() if name in names})
        if matches:
            result[topic] = matches
    return result


def propose(film: Film, focus: Focus | None) -> Nomination | None:
    if not film.sci_fi:
        return None
    names = TOPICS[focus] if focus else KEYWORDS
    refs = [
        f"{film.tmdb_id}/keyword/{k}" for k, name in sorted(film.keywords.items()) if name in names
    ]
    if focus and not refs:
        return None
    return Nomination(tmdb_id=film.tmdb_id, evidence=[f"{film.tmdb_id}/genre/878", *refs])
