"""Disposable single-owner database per test."""

import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.schema import CreateSchema, DropSchema

from app.config.database import Settings, build_engine, postgres_url
from app.main import create_app
from app.models.base import Base
from app.models.profile_model import ProfileState


@pytest.fixture
def isolated_api():
    raw = os.getenv("TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Set TEST_DATABASE_URL to a disposable PostgreSQL database")
    settings = Settings(database_url=raw, tmdb_read_access_token=None)
    schema = "test_memory_" + uuid4().hex
    engine = build_engine(settings.database_url)
    isolated = postgres_url(settings.database_url).update_query_dict(
        {"options": f"-csearch_path={schema}"}
    )
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
        conn.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        Base.metadata.create_all(conn, checkfirst=False)
        conn.execute(ProfileState.__table__.insert().values(id=1))
    try:
        with TestClient(
            create_app(
                Settings(
                    database_url=isolated.render_as_string(hide_password=False),
                    tmdb_read_access_token=None,
                )
            )
        ) as client:
            assert client.get("/ready").status_code == 200
            yield client
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        engine.dispose()
