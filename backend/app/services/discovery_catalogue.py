"""Read only the fields needed for a mission. Never forward the user's brief or notes."""

from app.agents.thriller import INVESTIGATION
from app.schemas.mission_schema import Criteria, Film
from app.schemas.scoring_schema import Candidate
from app.services.movie_service import _text, _year
from app.services.tmdb import CatalogueError, TmdbClient

MAX_DETAILS = 9


def valid_id(value: object) -> bool:
    return type(value) is int and 0 < value <= 2147483647


class DiscoveryCatalogue:
    def __init__(self, client: TmdbClient):
        self.client = client

    def search(self, spec: Criteria) -> list[int]:
        params = {"include_adult": "false", "language": "en-US", "page": 1}
        if spec.intent != "filters":
            params["with_genres"] = "53"
        if spec.year_from:
            params["primary_release_date.gte"] = f"{spec.year_from}-01-01"
        if spec.year_to:
            params["primary_release_date.lte"] = f"{spec.year_to}-12-31"
        if spec.original_language:
            params["with_original_language"] = spec.original_language
        if spec.max_runtime:
            params["with_runtime.lte"] = spec.max_runtime
        data = self.client.get("discover/movie", retry=False, **params)
        rows = data.get("results")
        if not isinstance(rows, list):
            raise CatalogueError(502, "Invalid discovery page")
        ids = [r["id"] for r in rows[:20] if isinstance(r, dict) and valid_id(r.get("id"))]
        if rows and not ids:
            raise CatalogueError(502, "Invalid discovery IDs")
        return ids

    def details(self, key: int, *, keywords: bool) -> Film | None:
        params = {"append_to_response": "keywords"} if keywords else {}
        row = self.client.get(f"movie/{key}", retry=False, language="en-US", **params)
        if not valid_id(row.get("id")) or row["id"] != key or row.get("adult") is not False:
            return None
        genres = row.get("genres")
        tags = row.get("keywords")
        tags = tags.get("keywords") if isinstance(tags, dict) else None
        verified = {}
        for entry in tags[:100] if isinstance(tags, list) else []:
            if not isinstance(entry, dict) or not valid_id(entry.get("id")):
                continue
            name = (_text(entry.get("name")) or "").casefold()
            if name in INVESTIGATION:
                verified[str(entry["id"])] = name
        return Film(
            tmdb_id=key,
            title=_text(row.get("title")) or _text(row.get("original_title")),
            year=_year(row.get("release_date")),
            language=row.get("original_language"),
            runtime=row.get("runtime") or None,
            thriller=isinstance(genres, list)
            and any(
                isinstance(g, dict) and type(g.get("id")) is int and g["id"] == 53 for g in genres
            ),
            keywords=verified,
        )


class FixtureCatalogue:
    """Self-authored rows in an isolated ID space. No network or persistence."""

    films = {
        301: Film(
            tmdb_id=301,
            title="Glass Ledger",
            year=2007,
            language="ko",
            runtime=108,
            thriller=True,
            keywords={"11": "detective"},
        ),
        302: Film(
            tmdb_id=302,
            title="Last Platform",
            year=2014,
            language="en",
            runtime=115,
            thriller=True,
            keywords={"12": "investigation"},
        ),
        303: Film(
            tmdb_id=303,
            title="A Long Night",
            year=2010,
            language="en",
            runtime=142,
            thriller=True,
            keywords={},
        ),
        304: Film(
            tmdb_id=304,
            title="Quiet Streets",
            year=2009,
            language="ko",
            runtime=99,
            thriller=False,
            keywords={},
        ),
        305: Film(
            tmdb_id=305,
            title="Static",
            year=2002,
            language="ko",
            runtime=95,
            thriller=True,
            keywords={},
        ),
    }
    observations = [
        Candidate(tmdb_id=301, features={"pacing": {"level": "slow"}}),
        Candidate(tmdb_id=302, features={"pacing": {"level": "fast"}}),
    ]

    def search(self, spec: Criteria) -> list[int]:
        return list(self.films)

    def details(self, key: int, *, keywords: bool) -> Film:
        return self.films[key]
