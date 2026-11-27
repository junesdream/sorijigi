"""Shared API test setup: app with a temp database, fake checks (no LLM, no Chroma)."""

import pytest
from fastapi.testclient import TestClient
from sse_starlette.sse import AppStatus

from music_rights_agent.api.main import create_app
from music_rights_agent.config import Settings
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.graph.nodes import report as report_node
from music_rights_agent.schemas.report import Finding
from music_rights_agent.schemas.usage import NodeUsage

VALID = {
    "title": "Song",
    "artist": "Artist",
    "ai_tool": "suno",
    "target_platforms": ["spotify", "youtube_channel"],
    "monetize": True,
}


@pytest.fixture(autouse=True)
def reset_sse_status():
    AppStatus.should_exit = False  # sse-starlette keeps this flag process-wide
    yield
    AppStatus.should_exit = False


@pytest.fixture
def calls(monkeypatch) -> list[str]:
    """Replaces run_check with a fake; the list records which nodes ran."""
    ran: list[str] = []

    async def run_check(check, sources, track):
        node = "license_check" if check == "license" else str(check)
        ran.append(node)
        finding = Finding(check=check, verdict="unclear", reasoning="fake",
                          monetization="unclear", monetization_note="fake")
        usage = NodeUsage(node=node, tokens_in=2, tokens_out=3, cost_usd=0.01, duration_s=0.1)
        return {"findings": [finding], "usage": [usage], "total_cost_usd": 0.01}

    monkeypatch.setattr(license_node, "run_check", run_check)
    monkeypatch.setattr(platform_node, "run_check", run_check)
    monkeypatch.setattr(report_node, "get_chunk_metadata", lambda ids: {})
    return ran


@pytest.fixture
def client(tmp_path, calls):
    # Settings override: the app gets its own Settings with a temp data_dir (-> temp app.db).
    with TestClient(create_app(Settings(_env_file=None, data_dir=tmp_path))) as c:
        yield c
