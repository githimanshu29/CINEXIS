from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, create_engine, make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )
    database_url: SecretStr | None = None
    migration_database_url: SecretStr | None = None
    tmdb_read_access_token: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    gemini_free_only: bool = False
    groq_free_only: bool = False
    gemini_model: str = "gemini-3.1-flash-lite"
    groq_model: str = "openai/gpt-oss-20b"
    llm_daily_limit: int = Field(default=1, ge=0, le=100)
    llm_minute_limit: int = Field(default=1, ge=0, le=10)
    llm_max_attempts: int = Field(default=1, ge=1, le=2)


def postgres_url(value: SecretStr) -> URL:
    try:
        url = make_url(value.get_secret_value())
    except (ArgumentError, ValueError):
        raise ValueError("Invalid PostgreSQL connection string") from None
    if url.get_backend_name() not in {"postgresql", "postgres"} or not url.database:
        raise ValueError("Expected a PostgreSQL URL including the database name")
    return url.set(drivername="postgresql+psycopg")


def build_engine(value: SecretStr):
    return create_engine(
        postgres_url(value),
        pool_pre_ping=True,
        pool_timeout=5,
        connect_args={"connect_timeout": 5},
        hide_parameters=True,
    )


def get_session(request: Request) -> Iterator[Session]:
    engine = request.app.state.engine
    if engine is None:
        raise HTTPException(503, "Database is not configured")
    with Session(engine) as session:
        yield session


DatabaseSession = Annotated[Session, Depends(get_session)]
