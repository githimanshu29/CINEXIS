from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

TmdbId = Annotated[int, Field(gt=0, le=2_147_483_647)]
Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=250, pattern=r"^[^\x00]+$"),
]


class MovieSummary(BaseModel):
    tmdb_id: TmdbId
    title: Title
    original_title: str | None = None
    original_language: str | None = None
    release_year: int | None = None
    poster_url: str
    poster_is_placeholder: bool


class MovieDetails(MovieSummary):
    overview: str | None
    runtime_minutes: int | None
    genres: list[str]
    directors: list[str]
    cast: list[str]
    backdrop_url: str | None
    tmdb_url: str


class SearchResults(BaseModel):
    page: int
    total_pages: int
    results: list[MovieSummary]
