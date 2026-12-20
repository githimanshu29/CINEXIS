from typing import Annotated

from fastapi import Query

from app.schemas.movie_schema import MovieDetails, SearchResults, TmdbId
from app.services import movie_service
from app.services.tmdb import Catalogue

Language = Annotated[str, Query(pattern=r"^[a-z]{2}(?:-[A-Z]{2})?$", examples=["en-US", "hi-IN"])]


def search_movies(
    catalogue: Catalogue,
    query: Annotated[str, Query(min_length=1, max_length=200, pattern=r"\S")],
    year: Annotated[int | None, Query(ge=1880, le=2100)] = None,
    language: Language = "en-US",
    page: Annotated[int, Query(ge=1, le=500)] = 1,
) -> SearchResults:
    """Compare titles, release years and artwork before selecting a TMDB ID."""
    return movie_service.search(catalogue, query.strip(), year, language, page)


def movie_details(
    tmdb_id: TmdbId, catalogue: Catalogue, language: Language = "en-US"
) -> MovieDetails:
    """Resolve one film by TMDB ID. No personal data is sent to TMDB."""
    return movie_service.details(catalogue, tmdb_id, language)
