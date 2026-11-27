"""API skeleton tests: real lifespan and SQLite on a temp file, no LLM calls."""

import pytest
from fastapi.testclient import TestClient

from music_rights_agent.api.main import create_app
from music_rights_agent.config import Settings
from music_rights_agent.storage.runs import get_run

VALID = {
    "title": "Song",
    "artist": "Artist",
    "ai_tool": "suno",
    "target_platforms": ["spotify"],
    "monetize": True,
}


@pytest.fixture
def client(tmp_path):
    # Settings override: the app gets its own Settings with a temp data_dir (-> temp app.db).
    with TestClient(create_app(Settings(data_dir=tmp_path))) as c:
        yield c


def test_health_ok(client) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_run_returns_id_and_is_stored(client) -> None:
    response = client.post("/runs", json=VALID)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "created"
    assert len(body["run_id"]) == 32
    # The connection lives in TestClient's event loop, so query through its portal.
    row = client.portal.call(get_run, client.app.state.db, body["run_id"])
    assert row is not None
    assert row["status"] == "created"
    assert '"title":"Song"' in row["input_json"]


def test_invalid_input_returns_422(client) -> None:
    response = client.post("/runs", json={**VALID, "target_platforms": []})

    assert response.status_code == 422
