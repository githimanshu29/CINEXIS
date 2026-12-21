from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.movie_model import Movie
from app.schemas.movie_schema import MovieSummary


def saved_title(session: Session, tmdb_id: int) -> str | None:
    return session.scalar(select(Movie.title).where(Movie.tmdb_id == tmdb_id))


def save_once(session: Session, movie: MovieSummary) -> str:
    return save_identity(session, movie.tmdb_id, movie.title, movie.release_year)


def save_identity(session: Session, tmdb_id: int, title: str, release_year: int | None) -> str:
    # Simultaneous first watches may resolve the same ID. Keep one shared label.
    stmt = (
        insert(Movie)
        .values(
            tmdb_id=tmdb_id,
            title=title,
            release_year=release_year,
        )
        .on_conflict_do_nothing(index_elements=["tmdb_id"])
    )
    session.execute(stmt)
    return session.scalars(select(Movie.title).where(Movie.tmdb_id == tmdb_id)).one()
