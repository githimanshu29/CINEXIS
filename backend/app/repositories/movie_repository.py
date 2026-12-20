from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.movie_model import Movie
from app.schemas.movie_schema import MovieSummary


def saved_title(session: Session, tmdb_id: int) -> str | None:
    return session.scalar(select(Movie.title).where(Movie.tmdb_id == tmdb_id))


def save_once(session: Session, movie: MovieSummary) -> str:
    # Simultaneous first watches may resolve the same ID. Keep one shared label.
    stmt = (
        insert(Movie)
        .values(
            tmdb_id=movie.tmdb_id,
            title=movie.title,
            release_year=movie.release_year,
        )
        .on_conflict_do_nothing(index_elements=["tmdb_id"])
    )
    session.execute(stmt)
    return session.scalars(select(Movie.title).where(Movie.tmdb_id == movie.tmdb_id)).one()
