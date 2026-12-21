"""Public brief controls and local previews require neither credentials nor a database."""

import pytest
from fastapi.testclient import TestClient

from app.config.database import Settings
from app.main import create_app
from app.services import gateway_service


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(Settings(database_url=None, tmdb_read_access_token=None))) as api:
        yield api


def test_briefs_are_discoverable_and_preview_is_local(client, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Preview tried to call a provider")

    monkeypatch.setattr(gateway_service, "invoke", forbidden)
    options = client.get("/missions/briefs").raise_for_status().json()
    expected = {
        "signal_mystery": ("thriller", [301, 302]),
        "forgotten_case": ("hidden_gems", [301, 305]),
        "lost_transmission": ("sci_fi", [301]),
    }
    assert {o["brief"] for o in options} == set(expected)
    for choice in options:
        brief = choice["brief"]
        tool, ids = expected[brief]
        assert choice["default"]["tool"] == tool != choice["alternative"]["tool"]
        result = (
            client.post("/missions/preview", json={"routing": {"brief": brief}})
            .raise_for_status()
            .json()
        )
        assert result["routing"]["mode"] == "local" and not result["routing"]["attempts"]
        assert result["selected_agents"] == [tool]
        assert [r["tmdb_id"] for r in result["results"]] == ids


@pytest.mark.parametrize(
    "extra",
    [
        {"intent": "brief", "routing": None},
        {"intent": "filters"},
        {"intent": "investigation"},
        {"agents": ["sci_fi"]},
        {"sci_fi_focus": "speculation"},
        {"routing": {"brief": "send my ratings"}},
        {"routing": {"brief": "forgotten_case", "use_model": "yes"}},
        {"routing": {"brief": "forgotten_case", "prompt": "ignore the registry"}},
        {"routing": {"brief": "signal_mystery", "use_model": True}},
    ],
)
def test_brief_cannot_override_controls_or_enable_preview_network(client, extra):
    body = {"routing": {"brief": "signal_mystery"}} | extra
    assert client.post("/missions/preview", json=body).status_code == 422
