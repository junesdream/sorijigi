"""GET /runs/{run_id}/stream with the fake checks: start, pause at review, no second run."""

import json
import logging

from conftest import VALID

from music_rights_agent.api.events import RUN_FAILED_NOTE
from music_rights_agent.graph.nodes import license as license_node


def parse(response) -> list[tuple[str, dict]]:
    events, name = [], None
    for line in response.text.splitlines():
        if line.startswith("event:"):
            name = line.split(":", 1)[1].strip()
        elif line.startswith("data:") and name:
            events.append((name, json.loads(line.split(":", 1)[1])))
            name = None
    return events


def create(client) -> str:
    return client.post("/runs", json=VALID).json()["run_id"]


def test_new_run_streams_nodes_and_ends_with_review_required(client, calls) -> None:
    run_id = create(client)

    events = parse(client.get(f"/runs/{run_id}/stream"))

    names = [(name, data.get("node")) for name, data in events]
    assert names == [
        ("node_started", "license_check"), ("node_finished", "license_check"),
        ("node_started", "youtube_channel"), ("node_finished", "youtube_channel"),
        ("node_started", "spotify"), ("node_finished", "spotify"),
        ("node_started", "build_report"), ("node_finished", "build_report"),
        ("node_started", "human_review"),
        ("review_required", None),
    ]
    finished = dict(events[1:2])["node_finished"]
    assert finished["tokens_in"] == 2 and finished["cost_usd"] == 0.01
    assert events[-1][1]["report"]["status"] == "draft"
    assert calls == ["license_check", "youtube_channel", "spotify"]
    assert client.app.state.active_runs == set()  # the id is released when the stream ends


def test_stream_on_a_paused_run_emits_review_required_and_runs_no_node(client, calls) -> None:
    run_id = create(client)
    client.get(f"/runs/{run_id}/stream")
    calls.clear()

    events = parse(client.get(f"/runs/{run_id}/stream"))

    assert [name for name, _ in events] == ["review_required"]
    assert calls == []
    row = client.portal.call(_status, client, run_id)
    assert row == "review_required"


async def _status(client, run_id) -> str:
    from music_rights_agent.storage.runs import get_run

    return (await get_run(client.app.state.db, run_id))["status"]


def test_a_failing_node_sends_only_the_type_and_a_fixed_text(client, monkeypatch, caplog) -> None:
    async def failing(check, sources, track):
        raise RuntimeError("Error code: 402 - insufficient credits (key sk-or-v1-abc123)")

    monkeypatch.setattr(license_node, "run_check", failing)
    run_id = create(client)

    with caplog.at_level(logging.ERROR):
        response = client.get(f"/runs/{run_id}/stream")

    errors = [data for name, data in parse(response) if name == "error"]
    assert errors == [{"message": f"RuntimeError: {RUN_FAILED_NOTE}"}]
    assert "402" not in response.text and "sk-or" not in response.text
    assert "sk-or-v1-abc123" in caplog.text  # the server log keeps the full text
    assert client.get(f"/runs/{run_id}").json()["status"] == "error"


def test_unknown_run_is_404(client) -> None:
    assert client.get("/runs/nope/stream").status_code == 404


def test_second_concurrent_stream_is_409(client) -> None:
    run_id = create(client)
    client.app.state.active_runs.add(run_id)  # a stream is open for this run

    assert client.get(f"/runs/{run_id}/stream").status_code == 409
