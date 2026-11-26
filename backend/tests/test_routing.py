"""Graph routing without API calls: run_check is replaced by a fake that returns a Finding."""

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from music_rights_agent.graph import builder
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.graph.routing import PLATFORM_ORDER
from music_rights_agent.schemas.report import Finding, Verdict
from music_rights_agent.schemas.track import Platform, TrackInput

ALL_NODES = [p.value for p in PLATFORM_ORDER]


@pytest.fixture(autouse=True)
def fake_run_check(monkeypatch):
    async def run_check(check, sources, track):
        finding = Finding(
            check=check,
            verdict=Verdict.UNCLEAR,
            reasoning="fake",
            monetization="unclear",
            monetization_note="fake",
        )
        return {"findings": [finding]}

    monkeypatch.setattr(license_node, "run_check", run_check)
    monkeypatch.setattr(platform_node, "run_check", run_check)


def make_track(platforms: list[Platform]) -> TrackInput:
    track = TrackInput(
        title="Song",
        artist="Artist",
        ai_tool="suno",
        target_platforms=[Platform.SPOTIFY],
        monetize=True,
    )
    # model_copy skips validation, so an empty list (blocked by the schema) can still be tested.
    return track.model_copy(update={"target_platforms": platforms})


async def run(track: TrackInput) -> tuple[list[str], list[str]]:
    """Run until the human-review pause.

    Return (executed node names, finding checks), both in execution order."""
    graph = builder.build_workflow().compile(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "routing-test"}}
    executed: list[str] = []
    async for update in graph.astream({"track": track}, config=config, stream_mode="updates"):
        executed.extend(name for name in update if not name.startswith("__"))
    state = (await graph.aget_state(config)).values
    return executed, [str(f.check) for f in state["findings"]]


async def test_all_platforms_run_in_fixed_order():
    # Input order is deliberately reversed: the graph order must not depend on it.
    executed, checks = await run(make_track(list(reversed(PLATFORM_ORDER))))
    assert executed == ["license_check", *ALL_NODES, "build_report"]
    assert checks == ["license", *ALL_NODES]


async def test_only_selected_platforms_run():
    executed, checks = await run(make_track([Platform.SOUNDCLOUD, Platform.SPOTIFY]))
    assert executed == ["license_check", "spotify", "soundcloud", "build_report"]
    assert checks == ["license", "spotify", "soundcloud"]


async def test_no_platform_selected_goes_straight_to_report():
    executed, checks = await run(make_track([]))
    assert executed == ["license_check", "build_report"]
    assert checks == ["license"]
