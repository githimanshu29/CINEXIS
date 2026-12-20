"""Synthetic TMDB responses. No credentials or network access required."""

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config.database import Settings
from app.main import create_app
from app.services.tmdb import TmdbClient, get_catalogue

TOKEN = "test-only-read-token"
FILM = {
    "id": 777,
    "title": "Rain",
    "original_title": "बारिश",
    "release_date": "1999-02-01",
    "original_language": "hi",
    "poster_path": "/abc.jpg",
}
CDN = {
    "images": {
        "secure_base_url": "https://image.tmdb.org/t/p/",
        "poster_sizes": ["w500"],
        "backdrop_sizes": ["w780"],
    }
}


@pytest.fixture
def client_factory():
    providers = []

    def build(handler):
        app = create_app(Settings(database_url=None, tmdb_read_access_token=None))
        provider = TmdbClient(SecretStr(TOKEN), transport=httpx2.MockTransport(handler))
        providers.append(provider)
        app.dependency_overrides[get_catalogue] = lambda: provider
        return TestClient(app)

    yield build
    for provider in providers:
        provider.close()


def test_setup_independent_of_database():
    with TestClient(create_app(Settings(database_url=None, tmdb_read_access_token=None))) as client:
        result = client.get("/movies/search", params={"query": "Rain"})
        assert result.status_code == 503 and "TMDB_READ_ACCESS_TOKEN" in result.text
        assert client.get("/movies/777").status_code == 503
        assert client.get("/health").status_code == 200
        assert client.get("/movies/placeholder.svg").headers["content-type"] == "image/svg+xml"
        assert client.get("/ready").status_code == 503


def test_localised_search_separates_remakes_and_deduplicates_ids(client_factory):
    requests = []

    def provider(request):
        requests.append(request)
        assert request.url.host == "api.themoviedb.org"
        assert request.headers["authorization"] == f"Bearer {TOKEN}"
        assert TOKEN not in str(request.url)
        if request.url.path == "/3/configuration":
            return httpx2.Response(200, json=CDN)
        assert request.url.path == "/3/search/movie"
        assert request.url.params["query"] == "बारिश & Rain"
        assert request.url.params["language"] == "hi-IN"
        assert request.url.params["page"] == "2"
        return httpx2.Response(
            200,
            json={
                "total_pages": 3,
                "results": [
                    FILM,
                    FILM,
                    FILM | {"id": 778, "release_date": "2021-01-01"},
                    {"id": 779, "original_title": "बारिश", "release_date": ""},
                    {"id": "nope"},
                    None,
                ],
            },
        )

    with client_factory(provider) as client:
        result = client.get(
            "/movies/search", params={"query": " बारिश & Rain ", "language": "hi-IN", "page": 2}
        )
        assert result.status_code == 200
        assert TOKEN not in result.text
        films = result.json()["results"]
        assert [(f["tmdb_id"], f["release_year"]) for f in films] == [
            (777, 1999),
            (778, 2021),
            (779, None),
        ]
        assert films[0]["poster_url"] == "https://image.tmdb.org/t/p/w500/abc.jpg"
        assert films[2]["title"] == "बारिश" and films[2]["poster_is_placeholder"]
        assert len(requests) == 2


def test_no_matches_is_a_successful_search(client_factory):
    def provider(request):
        assert request.url.params["primary_release_year"] == "2020"
        return httpx2.Response(200, json={"total_pages": 0, "results": []})

    with client_factory(provider) as client:
        result = client.get("/movies/search?query=Rain&year=2020")
        assert result.json() == {"total_pages": 0, "results": [], "page": 1}


def test_details_credit_projection_and_artwork(client_factory):
    def provider(request):
        if request.url.path == "/3/configuration":
            return httpx2.Response(200, json=CDN)
        assert request.url.path == "/3/movie/777"
        assert request.url.params["append_to_response"] == "credits"
        return httpx2.Response(
            200,
            json=FILM
            | {
                "runtime": 112,
                "genres": [{"name": "Drama"}],
                "backdrop_path": "/night.jpg",
                "credits": {
                    "crew": [{"name": "A", "job": "Writer"}, {"name": "B", "job": "Director"}],
                    "cast": [{"name": "C"}],
                },
            },
        )

    with client_factory(provider) as client:
        data = client.get("/movies/777").json()
        assert data["backdrop_url"] == "https://image.tmdb.org/t/p/w780/night.jpg"
        assert data["genres"] == ["Drama"] and data["runtime_minutes"] == 112
        assert data["cast"] == ["C"] and data["directors"] == ["B"]


def test_artwork_outage_does_not_block_movie(client_factory):
    def provider(request):
        if request.url.path == "/3/configuration":
            raise httpx2.ReadTimeout("fixture")
        return httpx2.Response(200, json=FILM | {"backdrop_path": "https://other.invalid/img.jpg"})

    with client_factory(provider) as client:
        response = client.get("/movies/777")
        assert response.status_code == 200
        assert response.json()["poster_url"] == "/movies/placeholder.svg"
        assert response.json()["backdrop_url"] is None


@pytest.mark.parametrize(
    "path",
    [
        "/movies/search?query=%20",
        "/movies/search?query=sample&year=-1",
        "/movies/search?query=x&page=501",
        "/movies/0",
        "/movies/1?language=123",
    ],
)
def test_invalid_inputs_do_not_use_quota(client_factory, path):
    def provider(request):
        pytest.fail("Unexpected provider call")

    with client_factory(provider) as client:
        assert client.get(path).status_code == 422


@pytest.mark.parametrize(
    ("upstream", "expected"),
    [(401, 503), (403, 503), (404, 404), (429, 429), (500, 502), (302, 502)],
)
def test_no_raw_provider_errors_or_secrets(client_factory, upstream, expected):
    with client_factory(lambda request: httpx2.Response(upstream, text=TOKEN)) as client:
        response = client.get("/movies/777")
        assert response.status_code == expected
        assert TOKEN not in response.text


@pytest.mark.parametrize(
    "body", [b"invalid json", b"[]", b'{"id": 55, "title":"Wrong ID"}', b'{"id":777}']
)
def test_missing_or_mismatched_identity(client_factory, body):
    with client_factory(lambda request: httpx2.Response(200, content=body)) as client:
        assert client.get("/movies/777").status_code == 502


@pytest.mark.parametrize("recover", [True, False])
def test_dropped_connection_retries_once(client_factory, recover):
    calls = []

    def provider(request):
        calls.append(request.url.path)
        if len(calls) == 1 or not recover:
            raise httpx2.ReadError(TOKEN)
        return httpx2.Response(200, json={"total_pages": 0, "results": []})

    with client_factory(provider) as client:
        response = client.get("/movies/search", params={"query": "Rain"})
        assert response.status_code == (200 if recover else 502)
        assert calls == ["/3/search/movie", "/3/search/movie"]
        assert TOKEN not in response.text


def test_rate_limit_is_not_retried(client_factory):
    calls = []

    def provider(request):
        calls.append(request.url.path)
        return httpx2.Response(429)

    with client_factory(provider) as client:
        assert client.get("/movies/777").status_code == 429
        assert calls == ["/3/movie/777"]


def test_timeout(client_factory):
    def timeout(request):
        raise httpx2.ReadTimeout(TOKEN)

    with client_factory(timeout) as client:
        response = client.get("/movies/777")
        assert response.status_code == 504 and TOKEN not in response.text
