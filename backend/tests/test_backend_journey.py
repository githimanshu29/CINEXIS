"""Pre-UI contract and failure cases. No network or account credentials."""

from uuid import uuid4

import httpx2
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_missions_postgres import detail, page, wire

from app.repositories.mission_repository import checkpoints
from app.schemas.viewing_schema import AnswerInput
from app.services import gateway_service
from app.services.check_in import InvalidAnswer, questions, validate_answer


def test_optional_question_contract():
    assert [len(questions(s)) for s in ("watching", "stopped", "finished")] == [11, 12, 18]
    for key, choices in (
        ("liked", ["nothing", "acting"]),
        ("viewing_context", ["tired", "skip"]),
        ("viewing_context", ["none", "distracted"]),
    ):
        with pytest.raises(InvalidAnswer):
            validate_answer("finished", key, AnswerInput(choices=choices))
    for key in ("climax", "turning_point", "first_half"):
        with pytest.raises(InvalidAnswer):
            validate_answer("stopped", key, AnswerInput(choices=["curious"]))


@pytest.mark.postgres
def test_memory_receipt_ignores_private_cues_and_forgotten_answers(isolated_api):
    api = isolated_api
    path = (
        "/viewings/"
        + api.post("/viewings", json={"title": "Rain", "status": "finished"}).json()["id"]
    )

    def save(key, choices, **options):
        return (
            api.put(path + "/answers/" + key, json={"choices": choices} | options)
            .raise_for_status()
            .json()
        )

    answer = save("moment", ["confused"], minute=0, scene_cue="  PRIVATE-CUE  ", impact="helped")
    assert answer["learning"] == [] and answer["answers"][0]["scene_cue"] == "PRIVATE-CUE"
    assert answer == save(
        "moment", ["confused"], minute=0, scene_cue="PRIVATE-CUE", impact="helped"
    )
    assert save("moment", ["confused"], minute=1000, impact="hurt")["answers"][0]["revision"] == 2
    assert save("viewing_context", ["tired", "with_others"])["learning"] == []
    save("admiration", ["a_lot"])
    save("rewatch", ["no"])
    one = save("liked", ["pacing", "dialogue"])
    assert one["learning"][0]["direction"] == "unclear"
    two = save("pacing", ["slow"])
    assert two["profile_version"] == 7 and len(two["learning"]) == 2
    assert {v["status"] for v in two["learning"]} == {"provisional"}
    assert {v["current_preference"] for v in two["learning"]} == {"slow"}
    assert "PRIVATE-CUE" not in str(api.get("/profile").json())
    api.delete("/preferences/pacing").raise_for_status()
    assert api.get(path).json()["learning"] == []
    assert save("pacing", ["fast"])["learning"] == []
    for fields in (
        {"minute": True},
        {"minute": -1},
        {"minute": 1001},
        {"scene_cue": "x" * 181},
        {"scene_cue": "\x00"},
    ):
        assert (
            api.put(path + "/answers/moment", json={"choices": ["curious"]} | fields).status_code
            == 422
        )
    assert (
        api.put(path + "/answers/pacing", json={"choices": ["slow"], "minute": 10}).status_code
        == 422
    )


@pytest.mark.postgres
def test_interruption_minute_and_database_range(isolated_api):
    api = isolated_api
    path = (
        "/viewings/"
        + api.post("/viewings", json={"title": "Rain", "status": "stopped"}).json()["id"]
    )
    answer = (
        api.put(path + "/answers/stopped_reason", json={"choices": ["interrupted"], "minute": 12})
        .raise_for_status()
        .json()
    )
    assert (
        answer["learning"] == []
        and answer["rating"] is None
        and answer["answers"][0]["minute"] == 12
    )
    with pytest.raises(IntegrityError), api.app.state.engine.begin() as conn:
        conn.execute(text("UPDATE viewing_answers SET minute=1001"))
    assert api.get(path).json() == answer


@pytest.fixture
def catalogue(isolated_api):
    api = isolated_api
    with Session(api.app.state.engine) as session, checkpoints(session) as saver:
        saver.setup()
    requests = []
    options = {"down": False}

    def handle(request):
        requests.append(request.url)
        path = request.url.path
        if path.endswith("configuration"):
            if options["down"]:
                return httpx2.Response(503)
            return httpx2.Response(
                200,
                json={
                    "images": {
                        "secure_base_url": "https://image.tmdb.org/t/p/",
                        "poster_sizes": ["w500"],
                    }
                },
            )
        if path.endswith("discover/movie"):
            return httpx2.Response(
                200, json={"results": [{"id": k, "poster_path": "/r.jpg"} for k in range(301, 311)]}
            )
        if path.endswith(("now_playing", "movie/day")):
            return page()
        key = int(path.split("/")[-1])
        return detail(
            key,
            original_language="en" if key == 303 else "ko",
            origin_country=None if key == 305 else ["US" if key == 304 else "KR"],
            poster_path="/../bad.jpg" if key == 302 else "/r.jpg",
        )

    provider = wire(api, handle)
    try:
        yield api, requests, options
    finally:
        provider.close()


def discover(api, **options):
    return api.post("/missions", json={"intent": "filters"} | options).raise_for_status().json()


@pytest.mark.postgres
def test_fed_mission_keeps_poster_slot_and_respects_country(catalogue):
    api, calls, _ = catalogue
    data = discover(api, signals_region="IN", origin_country="KR")
    assert calls[0].params["with_origin_country"] == "KR"
    assert len(calls) == data["catalogue_calls"] == 12 and calls[-1].path.endswith("configuration")
    assert data["rejected"] == {"304": "country", "305": "country"}
    first, second = data["results"][:2]
    assert first["poster_url"] == "https://image.tmdb.org/t/p/w500/r.jpg"
    assert second["poster_is_placeholder"] and api.get(second["poster_url"]).status_code == 200
    assert first["fit_label"] == "unknown" and data["shortfall"] == 0
    again = discover(api, signals_region="IN", origin_country="US")
    assert again["catalogue_calls"] == 12 and len(calls) == 24
    assert sum(req.path.endswith("configuration") for req in calls) == 1
    assert again["shortfall"] == 4 and again["results"][0]["tmdb_id"] == 304
    assert api.post("/missions", json={"origin_country": "kr"}).status_code == 422


@pytest.mark.postgres
def test_artwork_outage_cannot_erase_candidates(catalogue):
    api, calls, options = catalogue
    options["down"] = True
    result = discover(api)
    assert result["status"] == "completed" and len(result["results"]) == 5
    assert all(c["poster_is_placeholder"] for c in result["results"])
    assert len(calls) == result["catalogue_calls"] == 11


@pytest.mark.postgres
def test_language_diversity_only_breaks_ties(catalogue):
    api, _, _ = catalogue
    plain = discover(api, limit=2)
    varied = discover(api, limit=2, diversify_languages=True)
    assert [c["tmdb_id"] for c in plain["results"]] == [301, 302]
    assert [c["tmdb_id"] for c in varied["results"]] == [301, 303]
    assert varied["results"][1]["rank_before_diversity"] == 3
    assert "Language variety" in varied["results"][1]["explanation"]
    api.patch("/preferences/pacing", json={"choice": "slow"}).raise_for_status()
    body = [
        {"tmdb_id": key, "features": {"pacing": {"level": "fast" if key == 303 else "slow"}}}
        for key in (301, 302, 303)
    ]
    scored = discover(api, limit=2, diversify_languages=True, observations=body)
    assert [c["tmdb_id"] for c in scored["results"]] == [301, 302]
    assert scored["results"][1]["fit_label"] == "matches_known"


@pytest.mark.postgres
def test_replacement_no_model_replay_and_paginated_history(catalogue, monkeypatch):
    api, calls, _ = catalogue
    source = (
        api.post(
            "/missions", json={"routing": {"brief": "signal_mystery"}, "limit": 2, "exclude": [303]}
        )
        .raise_for_status()
        .json()
    )
    path = "/missions/" + source["id"]

    def forbidden(*args):
        pytest.fail("Cannot spend model quota on a replacement")

    monkeypatch.setattr(gateway_service, "route", forbidden)
    payload = {"id": str(uuid4())}
    result = api.post(path + "/replacement", json=payload).raise_for_status().json()
    assert [c["tmdb_id"] for c in result["results"]] == [304]
    assert result["selected_agents"] == ["thriller"] and result["routing"] is None
    n = len(calls)
    assert api.post(path + "/replacement", json=payload).json() == result and len(calls) == n
    assert api.get("/missions?scheduled=true").json() == []
    items = api.get("/missions?limit=1&offset=1&scheduled=false&status=completed").json()
    assert len(items) == 1 and items[0]["id"] == source["id"] and "spec" not in items[0]
    assert api.get("/missions?limit=101").status_code == 422
    empty = discover(api, origin_country="BR")
    assert (
        api.post("/missions/" + empty["id"] + "/replacement", json={"id": str(uuid4())}).status_code
        == 409
    )
    assert api.get(path).json() == source


@pytest.mark.postgres
def test_saved_cards_and_dismissal_scope(catalogue):
    api, _, _ = catalogue

    def event(run, key, kind, **extras):
        return api.post(
            "/missions/" + run["id"] + "/events", json={"tmdb_id": key, "kind": kind} | extras
        )

    first = discover(api)
    event(first, 301, "saved").raise_for_status()
    event(first, 302, "saved").raise_for_status()
    for key, reason in enumerate(
        ["wrong_mood", "unavailable", "already_seen", "never_show_again"], start=301
    ):
        response = event(first, key, "dismissed", reason=reason).raise_for_status().json()
        assert response == event(first, key, "dismissed", reason=reason).json()
    assert event(first, 301, "dismissed", reason="already_seen").status_code == 409
    assert event(first, 301, "saved", reason="wrong_mood").status_code == 422
    second = discover(api)
    assert second["rejected"] == {"303": "dismissed", "304": "dismissed"}
    event(second, 301, "saved").raise_for_status()
    cards = api.get("/missions/saved").raise_for_status().json()
    assert [c["card"]["tmdb_id"] for c in cards] == [301, 302]
    assert cards[0]["mission_id"] == second["id"]
    assert api.get("/missions/saved?offset=1&limit=1").json() == cards[1:]
    assert api.get("/profile").json()["version"] == 0
    with pytest.raises(IntegrityError), api.app.state.engine.begin() as conn:
        conn.execute(
            text("UPDATE recommendation_events SET reason='wrong_mood' WHERE kind='saved'")
        )


@pytest.mark.postgres
def test_discover_replays_swaps_and_keeps_impressions_on_their_own_mission(catalogue):
    api, calls, _ = catalogue

    def home():
        return api.get("/missions/discover").raise_for_status().json()["manual"]

    assert home() is None
    run = discover(api, limit=3)
    path = "/missions/" + run["id"]
    assert [c["shown"] for c in home()["results"]] == [False] * 3
    assert api.get("/activity/daily").json()["shown"] == 0
    payload = {"id": str(uuid4()), "replace_tmdb_id": 302}
    child = api.post(path + "/replacement", json=payload).raise_for_status().json()
    n = len(calls)
    assert api.post(path + "/replacement", json=payload).json() == child
    assert len(calls) == n
    assert (
        api.post(path + "/replacement", json=payload | {"replace_tmdb_id": 301}).status_code == 409
    )
    assert api.post(path + "/replacement", json=payload | {"id": str(uuid4())}).status_code == 409
    shelf = home()
    assert shelf["id"] == run["id"] and shelf["limit"] == 3
    assert [c["tmdb_id"] for c in shelf["results"]] == [301, 304, 303]
    replacement = shelf["results"][1]
    assert replacement["position"] == 2 and replacement["mission_id"] == child["id"]
    assert not replacement["saved"]
    save = {"kind": "saved", "tmdb_id": 304}
    assert api.post(path + "/events", json=save).status_code == 409
    for _ in range(2):
        api.post("/missions/" + child["id"] + "/events", json=save).raise_for_status()
    assert [card["saved"] for card in home()["results"]] == [False, True, False]
    assert api.get("/missions/saved").json()[0]["mission_id"] == child["id"]
    assert api.get("/activity/daily").json()["saved"] == 1
    assert api.get("/activity/daily").json()["shown"] == 0
    event = {"kind": "shown", "tmdb_id": 304, "position": 2}
    assert api.post(path + "/events", json=event).status_code == 409
    for _ in range(2):
        api.post("/missions/" + child["id"] + "/events", json=event).raise_for_status()
    assert home()["results"][1]["shown"]
    assert api.get("/activity/daily").json()["shown"] == 1
    for target in [301, 304]:
        api.post(
            path + "/replacement", json={"id": str(uuid4()), "replace_tmdb_id": target}
        ).raise_for_status()
    assert [c["tmdb_id"] for c in home()["results"]] == [305, 306, 303]
    assert api.get(path).json() == run


@pytest.mark.postgres
def test_discover_hides_dismissed_without_changing_historical_cards(catalogue):
    api, _, _ = catalogue
    root = discover(api, limit=2)
    path = "/missions/" + root["id"]
    for key, reason in [(301, "wrong_mood"), (302, "never_show_again")]:
        api.post(
            path + "/events", json={"tmdb_id": key, "kind": "dismissed", "reason": reason}
        ).raise_for_status()
    first = api.get("/missions/discover").raise_for_status().json()["manual"]
    assert first["hidden_count"] == 2 and first["results"] == []
    assert api.get(path).json() == root
    second = discover(api, limit=2)
    assert [c["tmdb_id"] for c in second["results"]] == [301, 303]
    api.post("/viewings", json={"tmdb_id": 301, "status": "finished"}).raise_for_status()
    shelf = api.get("/missions/discover").raise_for_status().json()["manual"]
    assert [c["tmdb_id"] for c in shelf["results"]] == [303]
    assert shelf["results"][0]["position"] == 2


@pytest.mark.postgres
def test_empty_swap_keeps_the_film(catalogue):
    api, _, _ = catalogue
    root = discover(api, origin_country="US")
    result = (
        api.post(
            "/missions/" + root["id"] + "/replacement",
            json={"id": str(uuid4()), "replace_tmdb_id": 304},
        )
        .raise_for_status()
        .json()
    )
    assert not result["results"]
    shelf = api.get("/missions/discover").raise_for_status().json()["manual"]
    assert shelf["results"][0]["tmdb_id"] == 304


@pytest.mark.postgres
def test_library_filters_before_paging_and_treats_pattern_characters_literally(isolated_api):
    api = isolated_api

    def log(title, status):
        return (
            api.post("/viewings", json={"title": title, "status": status})
            .raise_for_status()
            .json()["id"]
        )

    first = log("100%_Film / Rain", "stopped")
    log("100xxFilm / Rain", "stopped")
    log("100%_Film / Rain", "finished")
    last = log("100%_Film / Rain", "stopped")
    params = {"title": "  %_film /  ", "status": "stopped", "limit": 1}
    for offset, expected in enumerate([last, first]):
        page = api.get("/viewings", params=params | {"offset": offset}).raise_for_status().json()
        assert [v["id"] for v in page] == [expected]
    assert api.get("/viewings", params=params | {"offset": 2}).json() == []
    for invalid in [
        {"title": "   "},
        {"title": "x" * 251},
        {"title": "x\x00"},
        {"status": "saved"},
    ]:
        assert api.get("/viewings", params=invalid).status_code == 422


@pytest.mark.postgres
def test_check_in_revises_and_removes_evidence_without_erasing_moments(isolated_api):
    api = isolated_api
    v = (
        api.post("/viewings", json={"title": "Night ferry", "status": "finished"})
        .raise_for_status()
        .json()
    )
    path = "/viewings/" + v["id"]

    def answer(name, version, **data):
        return (
            api.put(f"{path}/answers/{name}?expected_version={version}", json=data)
            .raise_for_status()
            .json()
        )

    assert v["preference_summary"]["pacing"]["status"] == "unknown"
    assert answer("reaction", 0, choices=["loved"])["suggested_question_id"] == "liked"
    liked = answer("liked", 1, choices=["pacing"])
    assert liked["suggested_question_id"] == "pacing"
    assert liked["preference_summary"]["pacing"]["preferred"] is None
    slow = answer("pacing", 2, choices=["slow"])
    assert slow["suggested_question_id"] is None
    assert slow["preference_summary"]["pacing"]["supporting_views"] == 1
    assert slow["preference_summary"]["pacing"]["status"] == "provisional"
    moment = answer(
        "moment", 3, choices=["moved"], impact="mixed", minute=0, scene_cue="  Night platform  "
    )
    assert moment["preference_summary"] == slow["preference_summary"]
    assert {q["id"] for q in moment["answered_questions"]} == {
        "reaction",
        "liked",
        "pacing",
        "moment",
    }
    assert not {q["id"] for q in moment["remaining_questions"]} & {
        q["id"] for q in moment["answered_questions"]
    }
    assert "Night platform" not in str(moment["learning"])
    assert "Night platform" not in str(api.get("/profile").json())
    assert "prediction" not in str(moment).lower()
    fast = answer("pacing", 4, choices=["fast"])
    assert fast["preference_summary"]["pacing"]["preferred"] == "fast"
    assert api.delete(path + "/answers/pacing?expected_version=4").status_code == 409
    removed = api.delete(path + "/answers/pacing?expected_version=5").raise_for_status().json()
    assert removed["preference_summary"] == liked["preference_summary"]
    assert next(a for a in removed["answers"] if a["question_id"] == "moment")["minute"] == 0
    closed = (
        api.patch(path, json={"revision": 1, "check_in_dismissed": True}).raise_for_status().json()
    )
    assert not closed["remaining_questions"] and not closed["answered_questions"]
    assert closed["profile_version"] == removed["profile_version"] == 6
    opened = (
        api.patch(path, json={"revision": 2, "check_in_dismissed": False}).raise_for_status().json()
    )
    assert opened["answers"] == removed["answers"] and len(opened["answered_questions"]) == 3


@pytest.mark.postgres
def test_follow_up_prioritizes_unresolved_evidence_over_a_known_preference(isolated_api):
    api = isolated_api

    def watch():
        return (
            "/viewings/"
            + api.post("/viewings", json={"title": "Echo", "status": "finished"}).json()["id"]
            + "/answers/"
        )

    for pace in ("slow", "fast"):
        api.put(watch() + "pacing", json={"choices": [pace]}).raise_for_status()
    path = watch()
    api.put(path + "reaction", json={"choices": ["loved"]}).raise_for_status()
    response = (
        api.put(path + "liked", json={"choices": ["tension", "pacing"]}).raise_for_status().json()
    )
    assert response["preference_summary"]["pacing"]["status"] == "conflicted"
    assert response["suggested_question_id"] == "pacing"
    api.patch("/preferences/pacing", json={"choice": "steady"}).raise_for_status()
    assert (
        api.get(path.removesuffix("/answers/")).json()["suggested_question_id"]
        == "psychological_tension"
    )
