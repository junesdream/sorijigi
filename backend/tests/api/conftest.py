"""Shared API test setup: app with a temp database, fake checks (no LLM, no Chroma)."""

import asyncio
import itertools
import threading
from contextlib import ExitStack

import pytest
from fastapi.testclient import TestClient
from policy_watch_helpers import policy_web, write_policies
from sse_starlette.sse import AppStatus

from music_rights_agent.api import policy_check_run
from music_rights_agent.api.main import create_app
from music_rights_agent.config import Settings
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.graph.nodes import report as report_node
from music_rights_agent.policy_watch import runner
from music_rights_agent.schemas.policy_watch import ChangeAssessment
from music_rights_agent.schemas.report import Finding
from music_rights_agent.schemas.usage import NodeUsage

CODE = "test-access-code"  # the startup check needs at least 12 characters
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
def make_client(tmp_path, calls):
    """Builds apps with their own Settings (temp data_dir -> temp app.db) and closes them."""
    stack = ExitStack()
    count = itertools.count()

    def build(headers: dict | None = None, **settings) -> TestClient:
        values = {
            "access_code": CODE,
            "data_dir": tmp_path / f"app{next(count)}",
            "rate_limit_api": "1000/minute",  # out of the way; the tests of the limit lower it
            "rate_limit_catalogs": "1000/hour",  # (default 2/hour is tested explicitly)
            **settings,
        }
        app = create_app(Settings(_env_file=None, **values))
        return stack.enter_context(
            TestClient(app, headers={"X-Access-Code": CODE} if headers is None else headers)
        )

    yield build
    stack.close()


@pytest.fixture
def client(make_client):
    """A client that sends the right access code."""
    return make_client()


# ---- policy watcher (tests/api/test_policy_checks.py and test_policy_review.py) ----

RELEVANT = ChangeAssessment(
    relevant=True, topics=["monetization"], confidence="medium",
    summary="The payout threshold changed.", reasoning="It changes who can monetize.",
)


@pytest.fixture
def gate() -> threading.Event:
    """Open by default. A test that clears it holds the fake model call, so the check stays
    `running` until the test sets it again."""
    event = threading.Event()
    event.set()
    return event


@pytest.fixture
def assessed(monkeypatch, gate) -> list[str]:
    """Replaces the model call; the list records the files it was asked about."""
    files: list[str] = []

    async def assess_change(snapshot, changes):
        files.append(snapshot.file)
        while not gate.is_set():
            await asyncio.sleep(0.01)
        return RELEVANT, 0.02

    monkeypatch.setattr(runner, "assess_change", assess_change)
    return files


@pytest.fixture
def web(monkeypatch):
    """The fake web behind the HTTP client of the check (a real client would use the network)."""
    fake = policy_web()
    monkeypatch.setattr(policy_check_run, "make_client", lambda timeout_s: fake.client())
    return fake


@pytest.fixture
def watcher(make_client, assessed, web):
    """A client whose data directory holds the fixture snapshots."""
    def build(**settings):
        client = make_client(**settings)
        write_policies(client.app.state.settings.policies_dir)
        return client

    return build
