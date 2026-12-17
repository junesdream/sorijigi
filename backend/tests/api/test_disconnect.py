"""Client disconnect and run-id claiming of the stream generator, without LLM calls.

The disconnect is simulated the way sse-starlette does it: the generator is consumed in an anyio
task group and the group's cancel scope is cancelled (level-triggered: every await raises again).
"""

import asyncio

import anyio
import pytest

from music_rights_agent.api.streaming import run_events
from music_rights_agent.graph import builder
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.graph.nodes import report as report_node
from music_rights_agent.schemas.report import Finding
from music_rights_agent.schemas.run import RunStatus
from music_rights_agent.schemas.track import TrackInput
from music_rights_agent.schemas.usage import NodeUsage
from music_rights_agent.storage.runs import create_run, get_run
from music_rights_agent.storage.schema import init_tables

RUN_ID = "disconnect-test"
TRACK = TrackInput(title="Song", artist="Artist", ai_tool="suno",
                   target_platforms=["spotify"], monetize=True)


@pytest.fixture
def node_log(monkeypatch) -> dict:
    """Fake checks: spotify blocks until cancelled. Records what happened to it."""
    log = {"started": asyncio.Event(), "cancelled": asyncio.Event(), "finished": asyncio.Event()}

    async def run_check(check, sources, track):
        node = "license_check" if check == "license" else str(check)
        if node == "spotify":
            log["started"].set()
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                log["cancelled"].set()
                raise
            log["finished"].set()
        finding = Finding(check=check, verdict="unclear", reasoning="fake",
                          monetization="unclear", monetization_note="fake")
        usage = NodeUsage(node=node, tokens_in=1, tokens_out=1, cost_usd=0.01, duration_s=0.1)
        return {"findings": [finding], "usage": [usage], "total_cost_usd": 0.01}

    monkeypatch.setattr(license_node, "run_check", run_check)
    monkeypatch.setattr(platform_node, "run_check", run_check)
    monkeypatch.setattr(report_node, "get_chunk_metadata", lambda ids: {})
    return log


async def test_disconnect_cancels_the_running_node_and_the_run_can_resume(tmp_path, node_log):
    async with builder.build_graph(tmp_path / "app.db") as graph:
        db, active = graph.checkpointer.conn, set()
        await init_tables(db)  # the same tables as the app: the stream reads upload_packs
        await create_run(db, RUN_ID, TRACK.model_dump_json(), owner_id="owner-1")
        run = await get_run(db, RUN_ID)

        async def consume() -> None:
            async for _ in run_events(graph, db, active, run):
                pass

        async with anyio.create_task_group() as group:
            group.start_soon(consume)
            await asyncio.wait_for(node_log["started"].wait(), 5)
            group.cancel_scope.cancel()  # the client is gone

        # The node itself was cancelled (not left running detached) ...
        assert node_log["cancelled"].is_set()
        assert not node_log["finished"].is_set()
        # ... the run id is free again, the status says "interrupted" ...
        assert active == set()
        assert (await get_run(db, RUN_ID))["status"] == RunStatus.INTERRUPTED
        # ... and the finished node stays checkpointed: only spotify is still to do.
        snapshot = await graph.aget_state(builder.run_config(RUN_ID))
        assert snapshot.next == ("spotify",)
        assert [str(f.check) for f in snapshot.values["findings"]] == ["license"]


async def test_run_id_is_not_held_by_a_generator_that_never_starts() -> None:
    active: set[str] = set()
    generator = run_events(None, None, active, {"run_id": RUN_ID, "input_json": "{}"})

    assert active == set()  # nothing is claimed before the first iteration
    await generator.aclose()
    assert active == set()


async def test_second_generator_for_an_active_run_gets_an_error_event_and_keeps_the_claim():
    active = {RUN_ID}

    events = [e async for e in run_events(None, None, active, {"run_id": RUN_ID})]

    assert [e["event"] for e in events] == ["error"]
    assert active == {RUN_ID}  # the running stream still owns the id
