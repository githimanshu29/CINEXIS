"""Read only the fields needed for a mission. Never forward the user's brief or notes."""

from app.agents.sci_fi import KEYWORDS
from app.agents.thriller import INVESTIGATION
from app.schemas.mission_schema import Criteria, Film
from app.schemas.scoring_schema import Candidate
from app.services.movie_service import _text, _year, image_path
from app.services.tmdb import CatalogueError, TmdbClient

MAX_DETAILS = 9


def valid_id(value: object) -> bool:
    return type(value) is int and 0 < value <= 2147483647


class DiscoveryCatalogue:
    def __init__(self, client: TmdbClient):
        self.client = client
        self.detail_limit = MAX_DETAILS

    def search(self, spec: Criteria) -> list[int]:
        params = {"include_adult": "false", "language": "en-US", "page": 1}
        if spec.intent in ("thriller", "investigation"):
            params["with_genres"] = "53"
        elif spec.sci_fi_focus:
            params["with_genres"] = "878"
        elif spec.selected and "hidden_gems" not in spec.selected:
            params["with_genres"] = "|".join(
                g for a, g in (("thriller", "53"), ("sci_fi", "878")) if a in spec.selected
            )
        elif spec.selected == ["hidden_gems"]:
            params["vote_count.gte"] = 1
        if spec.year_from:
            params["primary_release_date.gte"] = f"{spec.year_from}-01-01"
        if spec.year_to:
            params["primary_release_date.lte"] = f"{spec.year_to}-12-31"
        if spec.original_language:
            params["with_original_language"] = spec.original_language
        if spec.origin_country:
            params["with_origin_country"] = spec.origin_country
        if spec.max_runtime:
            params["with_runtime.lte"] = spec.max_runtime
        data = self.client.get("discover/movie", retry=False, **params)
        ids = self._ids(data)
        # Search + both feeds + nine inspections would exhaust all twelve slots.
        if (
            getattr(spec, "signals_region", None)
            and self.client.needs_image_config
            and any(
                isinstance(row, dict) and image_path(row.get("poster_path"))
                for row in data["results"][:20]
            )
        ):
            self.detail_limit = MAX_DETAILS - 1
        return ids

    def feed(self, name: str, region: str) -> list[int]:
        if name == "now_playing":
            data = self.client.get("movie/now_playing", retry=False, region=region, page=1)
        else:
            data = self.client.get("trending/movie/day", retry=False)
        return self._ids(data)

    @staticmethod
    def _ids(data: dict) -> list[int]:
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
            if name in INVESTIGATION or name in KEYWORDS:
                verified[str(entry["id"])] = name
        genre_ids = (
            {g["id"] for g in genres if isinstance(g, dict) and valid_id(g.get("id"))}
            if isinstance(genres, list)
            else set()
        )
        votes = row.get("vote_count")
        countries = row.get("origin_country")
        return Film(
            tmdb_id=key,
            title=_text(row.get("title")) or _text(row.get("original_title")),
            year=_year(row.get("release_date")),
            language=row.get("original_language"),
            countries=[
                c
                for c in countries
                if isinstance(c, str)
                and len(c) == 2
                and c.isascii()
                and c.isalpha()
                and c.isupper()
            ]
            if isinstance(countries, list)
            else [],
            poster_path=image_path(row.get("poster_path")),
            runtime=row.get("runtime") or None,
            thriller=53 in genre_ids,
            sci_fi=878 in genre_ids,
            votes=votes if valid_id(votes) else None,
            keywords=verified,
        )


class FixtureCatalogue:
    """Self-authored rows in an isolated ID space. No network or persistence."""

    detail_limit = MAX_DETAILS

    films = {
        301: Film(
            tmdb_id=301,
            title="Glass Ledger",
            year=2007,
            language="ko",
            runtime=108,
            thriller=True,
            sci_fi=True,
            votes=12,
            keywords={"11": "detective", "21": "time travel"},
        ),
        302: Film(
            tmdb_id=302,
            title="Last Platform",
            year=2014,
            language="en",
            runtime=115,
            thriller=True,
            votes=800,
            keywords={"12": "investigation"},
        ),
        303: Film(
            tmdb_id=303,
            title="A Long Night",
            year=2010,
            language="en",
            runtime=142,
            thriller=True,
            sci_fi=True,
            votes=1300,
            keywords={"22": "alien invasion"},
        ),
        304: Film(
            tmdb_id=304,
            title="Quiet Streets",
            year=2009,
            language="ko",
            runtime=99,
            thriller=False,
            sci_fi=True,
            votes=300,
            keywords={"23": "friendship", "24": "dystopia"},
        ),
        305: Film(
            tmdb_id=305,
            title="Static",
            year=2002,
            language="ko",
            runtime=95,
            thriller=True,
            votes=100,
            keywords={},
        ),
    }
    observations = [
        Candidate(tmdb_id=301, features={"pacing": {"level": "slow"}}),
        Candidate(tmdb_id=302, features={"pacing": {"level": "fast"}}),
    ]

    def search(self, spec: Criteria) -> list[int]:
        return list(self.films)

    def details(self, key: int, *, keywords: bool) -> Film | None:
        return self.films[key]
