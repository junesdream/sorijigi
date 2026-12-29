from fastapi.testclient import TestClient

from music_rights_agent.api.main import app

client = TestClient(app)


def test_health_returns_ok() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["audio_mode"] in ("off", "light", "full", "check")
