import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.config.database import Settings, postgres_url
from app.main import create_app
from app.schemas.viewing_schema import AnswerInput, ViewingCreate
from app.services.check_in import InvalidAnswer, suggest_question, validate_answer


def test_root_redirects_to_docs_without_database():
    with TestClient(create_app(Settings(database_url=None))) as client:
        response = client.get("/", follow_redirects=False)
        assert response.status_code == 307
        assert response.headers["location"] == "/docs"


def test_no_database_does_not_block_question_preview():
    with TestClient(create_app(Settings(database_url=None))) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/ready").status_code == 503
        assert client.get("/docs").status_code == 200
        assert client.get("/openapi.json").status_code == 200
        response = client.get("/check-in/questions?status=finished")
        assert "ending" in {question["id"] for question in response.json()}
        for status in ["stopped", "watching"]:
            questions = client.get("/check-in/questions", params={"status": status}).json()
            assert all(q["id"] != "ending" and "ending" not in q["options"] for q in questions)
        assert client.get("/check-in/questions?status=unknown").status_code == 422


def test_neon_url_keeps_ssl_and_escaped_password():
    url = postgres_url(
        SecretStr("postgresql://db:secret%40word@example.invalid/db?sslmode=require")
    )
    assert url.drivername == "postgresql+psycopg"
    assert url.password == "secret@word" and url.query["sslmode"] == "require"
    assert "secret" not in str(url)


@pytest.mark.parametrize("rating", [0, 11, 7.25, True, "9", float("nan")])
def test_reject_invalid_rating(rating):
    with pytest.raises(ValidationError):
        ViewingCreate(title="Test", status="finished", rating=rating)


@pytest.mark.parametrize("title", ["  ", "X" * 251, "a\x00b"])
def test_reject_invalid_title(title):
    with pytest.raises(ValidationError):
        ViewingCreate(title=title, status="finished")


@pytest.mark.parametrize(
    ("question", "choices", "impact"),
    [
        ("reaction", ["loved", "disliked"], None),
        ("reaction", ["loved"], "hurt"),
        ("ending", ["ambiguous", "ambiguous"], None),
        ("ending", ["made_up"], None),
        ("stopped_reason", ["interrupted"], None),
    ],
)
def test_invalid_choice_combinations(question, choices, impact):
    with pytest.raises(InvalidAnswer):
        validate_answer("finished", question, AnswerInput(choices=choices, impact=impact))


def test_adaptive_prompts_respect_uncertainty_and_bound_follow_ups():
    assert suggest_question("stopped", {}) == "stopped_reason"
    assert suggest_question("stopped", {"stopped_reason": ["interrupted"]}) is None
    assert suggest_question("finished", {"reaction": ["unsure"]}) is None
    assert suggest_question("finished", {"reaction": ["disliked"]}) == "disliked"
    assert suggest_question("finished", {"reaction": ["mixed"], "liked": ["acting"]}) == "disliked"
    assert (
        suggest_question(
            "finished", {"reaction": ["mixed"], "liked": ["acting"], "disliked": ["ending"]}
        )
        is None
    )


def test_follow_up_respects_uncertainty_and_manual_exploration():
    answers = {"reaction": ["liked"], "liked": ["pacing", "tension"]}
    assert (
        suggest_question("finished", answers, {"pacing": "provisional"}) == "psychological_tension"
    )
    assert (
        suggest_question(
            "finished", answers, {"pacing": "consistent", "psychological_tension": "explicit"}
        )
        is None
    )
    assert suggest_question("finished", {"reaction": ["unsure"], "liked": ["ending"]}) is None
    assert suggest_question("watching", {"reaction": ["liked"], "liked": ["ending"]}) is None
    assert (
        suggest_question("finished", {"reaction": ["liked"], "ending": ["ambiguous"]})
        == "ending_ambiguity"
    )
