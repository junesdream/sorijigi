"""POST /runs/{id}/review for a report with a stopped check (fake checks, no LLM calls)."""

import pytest
from conftest import VALID

from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.schemas.report import Finding

NOTE = "Check stopped: timed out after 90 s."


@pytest.fixture(autouse=True)
def spotify_stops(monkeypatch, calls):
    """Every check answers 'unclear'; the spotify check was stopped."""

    async def run_check(check, sources, track):
        stopped = str(check) == "spotify"
        text = NOTE if stopped else "fake"
        finding = Finding(check=check, verdict="unclear", reasoning=text, monetization="unclear",
                          monetization_note=text)
        return {"findings": [finding], **({"errors": [f"spotify: {NOTE}"]} if stopped else {})}

    monkeypatch.setattr(license_node, "run_check", run_check)
    monkeypatch.setattr(platform_node, "run_check", run_check)


def paused_run(client) -> str:
    run_id = client.post("/runs", json=VALID).json()["run_id"]
    client.get(f"/runs/{run_id}/stream")
    return run_id


def test_the_paused_report_marks_the_stopped_check(client) -> None:
    view = client.get(f"/runs/{paused_run(client)}").json()
    errors = {c["check"]: c["error"] for c in view["report"]["checks"]}
    assert errors == {"license": None, "spotify": NOTE, "youtube_channel": None}


def test_approving_without_a_reason_is_422_and_the_run_stays_paused(client) -> None:
    run_id = paused_run(client)
    response = client.post(f"/runs/{run_id}/review", json={"action": "approve"})
    assert response.status_code == 422
    assert "stopped or failed checks (spotify)" in response.json()["detail"]
    assert client.get(f"/runs/{run_id}").json()["status"] == "review_required"


def test_approving_with_a_reason_finishes_the_run(client) -> None:
    run_id = paused_run(client)
    body = {"action": "approve", "comment": "Provider timeout, checked the rules by hand."}
    response = client.post(f"/runs/{run_id}/review", json=body)
    assert response.status_code == 200 and response.json()["status"] == "approved"
