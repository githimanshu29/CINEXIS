import re
from datetime import date

from pydantic import ValidationError

from app.schemas.movie_schema import MovieDetails, MovieSummary, SearchResults
from app.services.tmdb import CatalogueError, TmdbClient

PLACEHOLDER = "/movies/placeholder.svg"


def _text(value: object) -> str | None:
    return (value.strip() or None) if isinstance(value, str) else None


def _year(value: object) -> int | None:
    try:
        return date.fromisoformat(value).year
    except (TypeError, ValueError):
        return None


def image_path(path: object) -> str | None:
    if not isinstance(path, str) or not re.fullmatch(
        r"/[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp)", path
    ):
        return None
    return path


def image_url(config: dict, path: object, kind: str) -> str | None:
    path = image_path(path)
    if not path:
        return None
    sizes = config.get(f"{kind}_sizes")
    size = "w500" if kind == "poster" else "w780"
    if config.get("secure_base_url") != "https://image.tmdb.org/t/p/":
        return None
    if not isinstance(sizes, list) or size not in sizes:
        return None
    return f"https://image.tmdb.org/t/p/{size}{path}"


def _artwork(client: TmdbClient, path: object, kind: str) -> str | None:
    return image_url(client.image_config(), path, kind) if image_path(path) else None


def _summary(client: TmdbClient, row: dict) -> MovieSummary:
    original = _text(row.get("original_title"))
    poster = _artwork(client, row.get("poster_path"), "poster")
    try:
        return MovieSummary(
            tmdb_id=row.get("id"),
            title=_text(row.get("title")) or original,
            original_title=original,
            original_language=_text(row.get("original_language")),
            release_year=_year(row.get("release_date")),
            poster_url=poster or PLACEHOLDER,
            poster_is_placeholder=poster is None,
        )
    except ValidationError:
        raise CatalogueError(502, "TMDB returned incomplete movie identity") from None


def search(
    client: TmdbClient, query: str, year: int | None, language: str, page: int
) -> SearchResults:
    filters = {"primary_release_year": year} if year else {}
    payload = client.get(
        "search/movie", query=query, language=language, page=page, include_adult="false", **filters
    )
    rows = payload.get("results")
    pages = payload.get("total_pages")
    if not isinstance(rows, list) or type(pages) is not int or pages < 0:
        raise CatalogueError(502, "Invalid TMDB search response")

    matches = {}
    for row in rows:
        if not isinstance(row, dict) or type(row.get("id")) is not int:
            continue
        try:
            movie = _summary(client, row)
        except CatalogueError:
            continue
        matches.setdefault(movie.tmdb_id, movie)
    if rows and not matches:
        raise CatalogueError(502, "No valid identities in TMDB results")
    return SearchResults(page=page, total_pages=pages, results=list(matches.values()))


def _names(rows: object, job: str | None = None) -> list[str]:
    if not isinstance(rows, list):
        return []
    return [
        name
        for row in rows
        if isinstance(row, dict)
        and (job is None or row.get("job") == job)
        and (name := _text(row.get("name")))
    ]


def details(client: TmdbClient, tmdb_id: int, language: str = "en-US") -> MovieDetails:
    data = client.get(f"movie/{tmdb_id}", language=language, append_to_response="credits")
    if type(data.get("id")) is not int or data["id"] != tmdb_id:
        raise CatalogueError(502, "TMDB returned a different movie ID")
    summary = _summary(client, data)
    credits = data.get("credits")
    credits = credits if isinstance(credits, dict) else {}
    runtime = data.get("runtime")
    return MovieDetails(
        **summary.model_dump(),
        overview=_text(data.get("overview")),
        runtime_minutes=runtime if type(runtime) is int and runtime > 0 else None,
        genres=_names(data.get("genres")),
        directors=_names(credits.get("crew"), "Director"),
        cast=_names(credits.get("cast"))[:5],
        backdrop_url=_artwork(client, data.get("backdrop_path"), "backdrop"),
        tmdb_url=f"https://www.themoviedb.org/movie/{tmdb_id}",
    )
