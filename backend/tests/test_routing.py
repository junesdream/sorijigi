"""Graph routing without API calls: run_check is replaced by a fake that returns a Finding."""

import pytest

from music_rights_agent.graph import builder
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.graph.routing import PLATFORM_ORDER
from music_rights_agent.schemas.report import Finding, Verdict
from music_rights_agent.schemas.track import TrackInput

ALL_NODES = [p.value for p in PLATFORM_ORDER]


@pytest.fixture(autouse=True)
def fake_run_check(monkeypatch):
    async def run_check(check, sources, track):
        return {"findings": [Finding(check=check, verdict=Verdict.UNCLEAR, reasoning="fake")]}

    monkeypatch.setattr(license_node, "run_check", run_check)
    monkeypatch.setattr(platform_node, "run_check", run_check)


def make_track(platforms: list[str]) -> TrackInput:
    track = TrackInput(
        title="Song", artist="Artist", ai_tool="suno", target_platforms=["spotify"], monetize=True
    )
    # model_copy skips validation, so an empty list (blocked by the schema) can still be tested.
    return track.model_copy(update={"target_platforms": platforms})


async def run(track: TrackInput) -> tuple[list[str], list[str]]:
    """Return (executed node names, finding checks), both in execution order."""
    graph = builder.build_workflow().compile()
    executed: list[str] = []
    async for update in graph.astream({"track": track}, stream_mode="updates"):
        executed.extend(update)
    state = await graph.ainvoke({"track": track})
    return executed, [str(f.check) for f in state["findings"]]


async def test_all_platforms_run_in_fixed_order():
    # Input order is deliberately reversed: the graph order must not depend on it.
    executed, checks = await run(make_track(list(reversed(ALL_NODES))))
    assert executed == ["license_check", *ALL_NODES]
    assert checks == ["license", *ALL_NODES]


async def test_only_selected_platforms_run():
    executed, checks = await run(make_track(["soundcloud", "spotify"]))
    assert executed == ["license_check", "spotify", "soundcloud"]
    assert checks == ["license", "spotify", "soundcloud"]


async def test_no_platform_selected_ends_after_license():
    executed, checks = await run(make_track([]))
    assert executed == ["license_check"]
    assert checks == ["license"]
