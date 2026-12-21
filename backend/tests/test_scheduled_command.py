"""Drive the CLI with a real local timer and a disposable PostgreSQL search path."""

import sys
from threading import Timer

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session
from test_missions_postgres import detail, page, wire

from app.repositories.mission_repository import checkpoints
from app.scheduling import __main__ as job


@pytest.mark.postgres
def test_local_timer_runs_command_once_then_next_tick_is_idle(isolated_api, monkeypatch):
    client = isolated_api
    with Session(client.app.state.engine) as session, checkpoints(session) as saver:
        saver.setup()
    body = {
        "revision": 0,
        "settings": {
            "enabled": True,
            "timezone": "Asia/Kolkata",
            "local_time": "19:00",
            "mission": {"agents": ["thriller", "sci_fi", "hidden_gems"], "max_runtime": 120},
        },
    }
    client.put("/autonomy", json=body).raise_for_status()
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return page(301) if len(calls) == 1 else detail(301)

    provider = wire(client, handler)
    monkeypatch.setattr(job, "Settings", lambda: client.app.state.settings)
    monkeypatch.setattr(job, "TmdbClient", lambda token: provider)
    monkeypatch.setattr(sys, "argv", ["scheduler"])
    with client.app.state.engine.begin() as conn:
        conn.execute(text("UPDATE discovery_schedule SET next_run_at=now()-interval '1 day'"))
    outcomes = []
    timer = Timer(0.1, lambda: outcomes.append(job.main()))
    timer.start()
    timer.join(timeout=30)
    assert outcomes == [0]
    assert job.main() == 0
    assert calls == ["/3/discover/movie", "/3/movie/301"]
    result = client.get("/autonomy/latest").raise_for_status().json()
    assert result["results"][0]["tmdb_id"] == 301
    assert result["scheduled_for"] is not None
    assert client.get("/activity/daily").json()["scheduled"] == 1
