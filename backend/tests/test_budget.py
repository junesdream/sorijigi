"""Usage totals and the cost budget in the graph, without API calls (run_check is faked)."""

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from music_rights_agent.config import Settings
from music_rights_agent.graph import builder, routing
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.graph.nodes import report as report_node
from music_rights_agent.graph.routing import PLATFORM_ORDER
from music_rights_agent.schemas.report import Finding, Report, Verdict
from music_rights_agent.schemas.track import Platform, TrackInput
from music_rights_agent.schemas.usage import NodeUsage
from music_rights_agent.storage.checkpoints import make_serde

CONFIG = {"configurable": {"thread_id": "budget-test"}}


def make_track(platforms) -> TrackInput:
    return TrackInput(
        title="Song", artist="Artist", ai_tool="suno", target_platforms=platforms, monetize=True
    )


@pytest.fixture
def costs():
    """Cost reported per node by the fake run_check (None = OpenRouter reported no cost)."""
    return {"default": 0.1}


@pytest.fixture(autouse=True)
def fakes(monkeypatch, costs):
    async def run_check(check, sources, track):
        node = "license_check" if check == "license" else str(check)
        cost = costs.get(node, costs["default"])
        finding = Finding(
            check=check, verdict=Verdict.UNCLEAR, reasoning="fake", monetization="unclear",
            monetization_note="fake",
        )
        usage = NodeUsage(node=node, tokens_in=100, tokens_out=10, cost_usd=cost, duration_s=1.0)
        return {"findings": [finding], "usage": [usage], "total_cost_usd": cost or 0.0}

    monkeypatch.setattr(license_node, "run_check", run_check)
    monkeypatch.setattr(platform_node, "run_check", run_check)
    monkeypatch.setattr(report_node, "get_chunk_metadata", lambda ids: {})
    use_settings(monkeypatch)


def use_settings(monkeypatch, **values) -> None:
    settings = Settings(_env_file=None, **values)
    for module in (routing, report_node, builder):
        monkeypatch.setattr(module, "get_settings", lambda: settings)


async def run(platforms) -> tuple[list[str], Report]:
    """Run until the review pause; return the executed nodes and the draft report."""
    graph = builder.build_workflow().compile(checkpointer=InMemorySaver(serde=make_serde()))
    executed: list[str] = []
    async for update in graph.astream(
        {"track": make_track(platforms)}, config=CONFIG, stream_mode="updates"
    ):
        executed.extend(name for name in update if not name.startswith("__"))
    return executed, (await graph.aget_state(CONFIG)).values["report"]


async def test_usage_is_summed_into_the_report():
    executed, report = await run([Platform.SPOTIFY, Platform.DEEZER])
    assert executed == ["license_check", "spotify", "deezer", "build_report"]
    assert [u.node for u in report.usage] == ["license_check", "spotify", "deezer"]
    assert (report.total_tokens_in, report.total_tokens_out) == (300, 30)
    assert report.total_cost_usd == pytest.approx(0.3)
    assert report.cost_complete is True
    assert report.errors == []


async def test_node_without_reported_cost_makes_the_total_incomplete(costs):
    costs["spotify"] = None
    _, report = await run([Platform.SPOTIFY, Platform.DEEZER])
    assert report.total_cost_usd == pytest.approx(0.2)  # only what OpenRouter reported
    assert report.cost_complete is False


async def test_no_cost_reported_at_all_gives_none(costs):
    costs["default"] = None
    _, report = await run([Platform.SPOTIFY])
    assert report.total_cost_usd is None
    assert report.cost_complete is False
    assert report.total_tokens_in == 200  # tokens are still counted


async def test_budget_reached_skips_the_remaining_platforms(monkeypatch):
    use_settings(monkeypatch, max_cost_usd=0.25)
    # 0.1 per node: license 0.1, 1st platform 0.2 (< 0.25), 2nd platform 0.3 (>= 0.25) -> stop.
    executed, report = await run(list(PLATFORM_ORDER))
    assert executed == ["license_check", "youtube_channel", "youtube_music_cid", "build_report"]

    skipped = [c for c in report.checks if c.reasoning == report_node.NOT_CHECKED_NOTE]
    assert [str(c.check) for c in skipped] == ["spotify", "apple_music", "deezer", "soundcloud"]
    for check in skipped:
        assert check.verdict is Verdict.UNCLEAR
        assert check.monetization == "unclear"
        assert check.monetization_note == "not checked: budget limit"
        assert check.evidence == []
    assert [str(c.check) for c in report.checks][:3] == [
        "license", "youtube_channel", "youtube_music_cid"
    ]
    assert len(report.errors) == 1 and "not checked: spotify" in report.errors[0]
    assert report.total_cost_usd == pytest.approx(0.3)


async def test_budget_is_checked_before_the_first_platform_too(monkeypatch):
    use_settings(monkeypatch, max_cost_usd=0.05)  # the license check alone costs 0.1
    executed, report = await run([Platform.SPOTIFY])
    assert executed == ["license_check", "build_report"]
    assert [str(c.check) for c in report.checks] == ["license", "spotify"]
    assert report.checks[1].monetization_note == "not checked: budget limit"


async def test_no_skip_marker_when_everything_was_checked():
    _, report = await run([Platform.SPOTIFY])
    assert all(c.reasoning == "fake" for c in report.checks)


def test_run_config_carries_the_recursion_limit(monkeypatch):
    use_settings(monkeypatch, recursion_limit=33)
    assert builder.run_config("t-1") == {
        "configurable": {"thread_id": "t-1"},
        "recursion_limit": 33,
    }
