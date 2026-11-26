"""Resume after a crash or a cancel, without API calls.

A fake run_check counts calls per node; checkpoints go to a real AsyncSqliteSaver on a temp file.
"Restart" = close the connection and open a NEW connection with a NEW compiled graph.
"""

import asyncio
from collections import Counter

import pytest
from langgraph.types import StateSnapshot

from music_rights_agent import cli
from music_rights_agent.config import Settings
from music_rights_agent.graph import builder
from music_rights_agent.graph.builder import DURABILITY
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.graph.nodes import report as report_node
from music_rights_agent.schemas.report import Finding, ReportStatus
from music_rights_agent.schemas.track import Platform, TrackInput
from music_rights_agent.schemas.usage import NodeUsage
from music_rights_agent.storage import checkpoints

THREAD = "resume-test"
CONFIG = builder.run_config(THREAD)
NODES = ["license_check", "youtube_channel", "spotify"]  # license + 2 platforms; 3rd = spotify
TRACK = TrackInput(
    title="Song", artist="Artist", ai_tool="suno",
    target_platforms=[Platform.YOUTUBE_CHANNEL, Platform.SPOTIFY], monetize=True,
)


class Script:
    """What the fake run_check does, and what it saw."""

    def __init__(self) -> None:
        self.calls: Counter[str] = Counter()
        self.crash: set[str] = set()  # raise on the next call of these nodes
        self.block: set[str] = set()  # hang on the next call of these nodes
        self.started = asyncio.Event()  # set when a blocking node starts


@pytest.fixture
def script(monkeypatch, tmp_path) -> Script:
    script = Script()

    async def run_check(check, sources, track):
        node = "license_check" if check == "license" else str(check)
        script.calls[node] += 1
        if node in script.crash:
            script.crash.discard(node)
            raise RuntimeError(f"crash in {node}")  # not transient: no retry
        if node in script.block:
            script.block.discard(node)
            script.started.set()
            await asyncio.Event().wait()
        finding = Finding(
            check=check, verdict="unclear", reasoning="fake", monetization="unclear",
            monetization_note="fake",
        )
        usage = NodeUsage(node=node, tokens_in=1, tokens_out=1, cost_usd=0.01, duration_s=0.1)
        return {"findings": [finding], "usage": [usage], "total_cost_usd": 0.01}

    monkeypatch.setattr(license_node, "run_check", run_check)
    monkeypatch.setattr(platform_node, "run_check", run_check)
    monkeypatch.setattr(report_node, "get_chunk_metadata", lambda ids: {})
    settings = Settings(_env_file=None, data_dir=tmp_path)
    monkeypatch.setattr(checkpoints, "get_settings", lambda: settings)  # build_graph() -> tmp db
    return script


async def resume() -> StateSnapshot:
    """Restart: new connection, new graph; continue the thread without new input."""
    async with builder.build_graph() as graph:
        async for _ in graph.astream(None, CONFIG, stream_mode="updates", durability=DURABILITY):
            pass
        return await graph.aget_state(CONFIG)


async def read_state() -> StateSnapshot:
    async with builder.build_graph() as graph:
        return await graph.aget_state(CONFIG)


def assert_resumed_cleanly(snapshot: StateSnapshot) -> None:
    """Ends at the review pause; every check and usage entry exactly once; no errors."""
    values = snapshot.values
    assert snapshot.next == ("human_review",)
    assert len(snapshot.interrupts) == 1
    assert [str(f.check) for f in values["findings"]] == ["license", "youtube_channel", "spotify"]
    assert [u.node for u in values["usage"]] == NODES
    assert values["total_cost_usd"] == pytest.approx(0.03)
    assert values["errors"] == []
    assert values["report"].total_tokens_in == 3


async def test_crash_in_third_node_resumes_without_repeating_nodes(script):
    script.crash.add("spotify")
    async with builder.build_graph() as graph:
        with pytest.raises(RuntimeError, match="crash in spotify"):
            await graph.ainvoke({"track": TRACK}, CONFIG, durability=DURABILITY)

    crashed = await read_state()  # after a restart
    assert crashed.next == ("spotify",)
    assert [str(f.check) for f in crashed.values["findings"]] == ["license", "youtube_channel"]

    assert_resumed_cleanly(await resume())
    assert script.calls == {"license_check": 1, "youtube_channel": 1, "spotify": 2}


async def test_cancel_while_the_third_node_runs_resumes_without_repeating_nodes(script):
    script.block.add("spotify")
    async with builder.build_graph() as graph:
        run = asyncio.create_task(graph.ainvoke({"track": TRACK}, CONFIG, durability=DURABILITY))
        await asyncio.wait_for(script.started.wait(), 5)
        run.cancel()
        with pytest.raises(asyncio.CancelledError):
            await run

    assert (await read_state()).next == ("spotify",)
    assert_resumed_cleanly(await resume())
    assert script.calls == {"license_check": 1, "youtube_channel": 1, "spotify": 2}


@pytest.mark.parametrize("after_node", [1, 2, 3])
async def test_cancel_right_after_a_node_finished_leaves_a_resumable_thread(script, after_node):
    """The consumer stops right after the update of node N arrives, i.e. around the write of
    that step's checkpoint. Depending on timing that write is lost and node N runs again, but
    the nodes before it are already committed (durability "sync") and the thread is intact."""
    reached = asyncio.Event()

    async def consume(graph) -> None:
        seen = 0
        updates = graph.astream(
            {"track": TRACK}, CONFIG, stream_mode="updates", durability=DURABILITY
        )
        async for _ in updates:
            seen += 1
            if seen == after_node:
                reached.set()
                await asyncio.Event().wait()

    async with builder.build_graph() as graph:
        run = asyncio.create_task(consume(graph))
        await asyncio.wait_for(reached.wait(), 5)
        run.cancel()
        with pytest.raises(asyncio.CancelledError):
            await run

    assert_resumed_cleanly(await resume())
    assert script.calls[NODES[after_node - 1]] in (1, 2)  # the node at the cancel point
    assert all(script.calls[node] == 1 for node in NODES if node != NODES[after_node - 1])


async def test_cli_resume_continues_and_finishes_the_review(script, monkeypatch, capsys):
    script.crash.add("spotify")
    async with builder.build_graph() as graph:
        with pytest.raises(RuntimeError):
            await graph.ainvoke({"track": TRACK}, CONFIG, durability=DURABILITY)
    monkeypatch.setattr(cli, "ask_decision", lambda: {"action": "approve", "comment": "ok"})

    await cli.run(THREAD, None)
    output = capsys.readouterr().out
    assert f"thread_id: {THREAD}" in output and "Resuming at: spotify" in output
    assert script.calls == {"license_check": 1, "youtube_channel": 1, "spotify": 2}
    final = await read_state()
    assert final.next == () and final.values["report"].status is ReportStatus.APPROVED
    assert len(final.values["findings"]) == 3

    await cli.run(THREAD, None)  # a finished run is only shown, never run again
    assert "already finished" in capsys.readouterr().out
    assert script.calls["spotify"] == 2


async def test_cli_resume_of_an_unknown_thread_is_a_clear_error(script):
    with pytest.raises(SystemExit, match="nothing to resume"):
        await cli.run("no-such-thread", None)
