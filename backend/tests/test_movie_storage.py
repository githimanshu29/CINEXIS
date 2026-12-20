"""Only synthetic identifiers go into the disposable PostgreSQL database."""

import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.config.database import Settings
from app.main import create_app
from app.models.movie_model import Movie
from app.services.tmdb import TmdbClient, get_catalogue

pytestmark = pytest.mark.postgres


@pytest.fixture
def catalogue_db():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a migrated disposable PostgreSQL database")
    calls = []
    app = create_app(Settings(database_url=url, tmdb_read_access_token=None))

    def handler(request):
        requested = int(request.url.path.split("/")[-1])
        calls.append(requested)
        return httpx2.Response(
            200,
            json={
                "id": requested if requested != 1 else 2,
                "title": "Duplicate Title",
                "release_date": "1995-02-03" if requested % 2 else "2024-04-05",
            },
        )

    provider = TmdbClient(SecretStr("mock"), transport=httpx2.MockTransport(handler))
    app.dependency_overrides[get_catalogue] = lambda: provider
    try:
        with TestClient(app) as client:
            yield client, calls
    finally:
        provider.close()


def new_id():
    return 1000 + uuid4().int % 1000000000


def test_retries_rewatches_and_remakes(catalogue_db):
    client, calls = catalogue_db
    film = new_id()
    body = {"id": str(uuid4()), "status": "finished", "tmdb_id": film}
    first = client.post("/viewings", json=body)
    assert first.status_code == 200
    assert first.json()["title"] == "Duplicate Title"
    assert first.json()["tmdb_id"] == film
    assert client.post("/viewings", json=body).json() == first.json()
    assert client.get("/viewings/" + body["id"]).json() == first.json()
    second = client.post("/viewings", json=body | {"id": str(uuid4())})
    assert second.json()["id"] != first.json()["id"]
    assert calls == [film]
    remake = client.post("/viewings", json=body | {"id": str(uuid4()), "tmdb_id": film + 1})
    assert remake.json()["tmdb_id"] == film + 1
    assert remake.json()["title"] == first.json()["title"]
    assert calls == [film, film + 1]
    manual = client.post("/viewings", json={"title": "Duplicate Title", "status": "finished"})
    assert manual.json()["tmdb_id"] is None


def test_invalid_identity_inputs_do_not_call_tmdb(catalogue_db):
    client, calls = catalogue_db
    for fields in [{}, {"tmdb_id": 0}, {"tmdb_id": True}, {"title": "X", "tmdb_id": 42}]:
        assert client.post("/viewings", json={"status": "finished", **fields}).status_code == 422
    assert calls == []


def test_rejected_identity_and_conflict_roll_back(catalogue_db):
    client, calls = catalogue_db
    body = {"id": str(uuid4()), "status": "finished", "tmdb_id": 1}
    assert client.post("/viewings", json=body).status_code == 502
    assert client.get("/viewings/" + body["id"]).status_code == 404
    film = new_id()
    assert client.post("/viewings", json=body | {"tmdb_id": film}).status_code == 200
    assert client.post("/viewings", json=body | {"tmdb_id": film + 1}).status_code == 409
    assert calls == [1, film]
    with Session(client.app.state.engine) as session:
        assert session.get(Movie, film + 1) is None


def test_history_is_offline_paginated_and_does_not_conflate_remakes(catalogue_db):
    client, calls = catalogue_db
    film = new_id()
    ids = []
    for tmdb_id in (film, film + 1, film):
        view = client.post("/viewings", json={"tmdb_id": tmdb_id, "status": "finished"}).json()
        ids.append(view["id"])
    path = f"/viewings?tmdb_id={film}&limit=1"
    assert client.get(path).json()[0]["id"] == ids[2]
    assert client.get(path + "&offset=1").json()[0]["id"] == ids[0]
    assert client.get(path + "&offset=2").json() == []
    assert client.get("/viewings?limit=101").status_code == 422
    assert calls == [film, film + 1]


def test_same_viewing_id_two_different_films(catalogue_db):
    client, _ = catalogue_db
    film = new_id()
    submission_id = str(uuid4())

    def submit(movie):
        return client.post(
            "/viewings", json={"id": submission_id, "tmdb_id": movie, "status": "finished"}
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, [film, film + 1]))
    assert sorted(r.status_code for r in results) == [200, 409]
    winning_id = client.get("/viewings/" + submission_id).json()["tmdb_id"]
    with Session(client.app.state.engine) as session:
        assert session.get(Movie, winning_id) is not None
        assert session.get(Movie, film + film + 1 - winning_id) is None


def test_simultaneous_watches_share_the_same_movie(catalogue_db):
    client, _ = catalogue_db
    film = new_id()

    def save(_):
        response = client.post("/viewings", json={"status": "finished", "tmdb_id": film})
        assert response.status_code == 200
        assert response.json()["tmdb_id"] == film
        return response.json()["id"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert len(set(pool.map(save, range(8)))) == 8
