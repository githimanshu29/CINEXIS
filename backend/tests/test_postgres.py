"""Run only against a migrated, disposable PostgreSQL database with synthetic data."""

import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.config.database import Settings
from app.main import create_app

pytestmark = pytest.mark.postgres


@pytest.fixture(scope="module")
def client():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a migrated disposable PostgreSQL database")
    with TestClient(create_app(Settings(database_url=url))) as api:
        assert api.get("/ready").status_code == 200
        yield api


def test_rewatch_is_a_new_viewing_and_retries_are_safe(client):
    data = {"id": str(uuid4()), "title": "  बारिश 🎬  ", "status": "finished", "rating": 8.5}
    first = client.post("/viewings", json=data)
    assert first.status_code == 200
    assert first.json()["title"] == "बारिश 🎬"
    assert first.json()["watched_at"] is None
    assert client.post("/viewings", json=data).json() == first.json()
    assert client.post("/viewings", json=data | {"rating": 3}).status_code == 409
    rewatch = client.post("/viewings", json=data | {"id": str(uuid4()), "rating": 3})
    assert rewatch.json()["rating"] == 3
    assert client.get("/viewings/" + data["id"]).json()["rating"] == 8.5


def test_stage_reactions_are_independent_and_correctable(client):
    view = client.post("/viewings", json={"title": "Test", "status": "finished"}).json()
    path = f"/viewings/{view['id']}"
    assert view["suggested_question_id"] == "reaction"

    def save(question, **data):
        result = client.put(f"{path}/answers/{question}", json=data)
        assert result.status_code == 200, result.text
        return result.json()

    assert save("reaction", choices=["mixed"])["suggested_question_id"] == "liked"
    assert save("liked", choices=["ending"])["suggested_question_id"] == "ending"
    assert (
        save("ending", choices=["confusing", "predictable"], impact="hurt")["suggested_question_id"]
        is None
    )
    save("midpoint", choices=["confused"], impact="helped")
    saved = save("ending", choices=["predictable", "confusing"], impact="hurt")
    answers = {a["question_id"]: a for a in saved["answers"]}
    assert answers["midpoint"]["impact"] == "helped"
    assert answers["ending"]["impact"] == "hurt"
    assert answers["ending"]["revision"] == 1
    changed = save("ending", choices=["predictable", "satisfying"], impact="mixed")
    assert next(a for a in changed["answers"] if a["question_id"] == "ending")["revision"] == 2
    assert client.get(path).json() == changed


def test_interruption_does_not_imply_dislike(client):
    view = client.post("/viewings", json={"title": "Test", "status": "stopped"}).json()
    path = f"/viewings/{view['id']}/answers/"
    assert client.put(path + "ending", json={"choices": ["rushed"]}).status_code == 422
    assert client.put(path + "liked", json={"choices": ["ending"]}).status_code == 422
    saved = client.put(path + "stopped_reason", json={"choices": ["interrupted"]}).json()
    assert len(saved["answers"]) == 1 and saved["rating"] is None
    assert saved["suggested_question_id"] is None


def test_concurrent_duplicate_answers_collapse(client):
    view = client.post("/viewings", json={"title": "Test", "status": "finished"}).json()
    path = f"/viewings/{view['id']}"

    def retry(_):
        return client.put(path + "/answers/liked", json={"choices": ["pacing"]}).status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        assert list(pool.map(retry, range(100))) == [200] * 100
    answers = client.get(path).json()["answers"]
    assert len(answers) == 1 and answers[0]["revision"] == 1


def test_invalid_requests(client):
    assert client.get(f"/viewings/{uuid4()}").status_code == 404
    assert client.post("/viewings", json={"title": "  ", "status": "watching"}).status_code == 422
    assert (
        client.post(
            "/viewings", json={"title": "Test", "status": "finished", "rating": 5.2}
        ).status_code
        == 422
    )
