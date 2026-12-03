"""Report, human review and finalize without API calls or Chroma.

run_check is a fake, chunk metadata comes from a dict, and the checkpointer is an InMemorySaver
with the project's serializer (so state types missing from its allowlist would show up here).
"""

from datetime import UTC

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from music_rights_agent.graph import builder
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.graph.nodes import report as report_node
from music_rights_agent.schemas.report import Citation, Finding, Report, ReportStatus, Verdict
from music_rights_agent.schemas.track import TrackInput
from music_rights_agent.storage.checkpoints import make_serde

CHUNK_ID = "spotify_ai_credits_help::1"
METADATA = {
    CHUNK_ID: {
        "source": "spotify",
        "file": "spotify_ai_credits_help.md",
        "url": "https://support.spotify.com/ie/artists/article/ai-credits/",
        "as_of": "2026-11-26",
    }
}
QUOTE = "AI credits show when a specific part of a track is generated with AI."


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    async def run_check(check, sources, track):
        if check == "spotify":
            citation = Citation(chunk_id=CHUNK_ID, file="x.md", url="https://x", quote=QUOTE)
            finding = Finding(
                check=check,
                verdict=Verdict.ALLOWED,
                reasoning="fake",
                required_actions=["Optional: add AI credits"],
                monetization="allowed",
                monetization_note="royalties regardless of tools",
                citations=[citation],
            )
        else:
            finding = Finding(
                check=check,
                verdict=Verdict.UNCLEAR,
                reasoning="fake",
                monetization="unclear",
                monetization_note="not covered",
            )
        return {"findings": [finding]}

    monkeypatch.setattr(license_node, "run_check", run_check)
    monkeypatch.setattr(platform_node, "run_check", run_check)
    def get_chunk_metadata(ids):
        return {i: METADATA[i] for i in ids if i in METADATA}

    monkeypatch.setattr(report_node, "get_chunk_metadata", get_chunk_metadata)


@pytest.fixture
def graph():
    return builder.build_workflow().compile(checkpointer=InMemorySaver(serde=make_serde()))


CONFIG = {"configurable": {"thread_id": "review-test"}}
TRACK = TrackInput(
    title="Song", artist="Artist", ai_tool="suno", plan_at_generation="pro",
    official_download=True, target_platforms=["soundcloud", "spotify"], monetize=True,
)


async def start(graph) -> dict:
    """Run until the review interrupt and return its payload."""
    output = await graph.ainvoke({"track": TRACK}, config=CONFIG)
    interrupts = output["__interrupt__"]
    assert len(interrupts) == 1
    return interrupts[0].value


async def resume(graph, value) -> dict:
    return await graph.ainvoke(Command(resume=value), config=CONFIG)


async def test_stops_at_interrupt_with_draft_report(graph):
    payload = await start(graph)
    assert payload["error"] is None
    report = Report.model_validate(payload["report"])
    assert report.status is ReportStatus.DRAFT
    assert report.disclaimer == "Not legal advice."
    assert [str(r.check) for r in report.checks] == ["license", "spotify", "soundcloud"]
    spotify = report.checks[1]
    assert spotify.verdict is Verdict.ALLOWED
    assert spotify.obligations == ["Optional: add AI credits"]
    # Monetization comes from the finding; the input flag is kept separately.
    assert spotify.monetization == "allowed"
    assert spotify.monetization_note == "royalties regardless of tools"
    assert spotify.intended_monetization is True
    assert report.checks[2].monetization == "unclear"
    evidence = spotify.evidence[0]
    # File and url come from the index metadata, not from the LLM-written citation.
    assert (evidence.source, evidence.file, evidence.as_of) == (
        "spotify", "spotify_ai_credits_help.md", "2026-11-26"
    )
    assert evidence.quote == QUOTE
    assert report.policy_as_of == {"spotify_ai_credits_help.md": "2026-11-26"}

    paused = await graph.aget_state(CONFIG)
    assert paused.next == ("human_review",)
    assert "review" not in paused.values


async def test_approve(graph):
    await start(graph)
    state = await resume(graph, {"action": "approve", "comment": "looks right"})
    report = state["report"]
    assert report.status is ReportStatus.APPROVED
    assert report.reviewer_comment == "looks right"
    assert report.reviewed_at is not None and report.reviewed_at.tzinfo is UTC
    assert not any(r.overridden_by_human for r in report.checks)
    assert (await graph.aget_state(CONFIG)).next == ()


async def test_edit_keeps_original_verdict(graph):
    await start(graph)
    override = {"platform": "spotify", "verdict": "not_allowed", "note": "impersonation"}
    state = await resume(graph, {"action": "edit", "overrides": [override], "comment": "checked"})
    report = state["report"]
    assert report.status is ReportStatus.EDITED
    assert report.reviewer_comment == "checked"
    spotify, soundcloud = report.checks[1], report.checks[2]
    assert spotify.verdict is Verdict.NOT_ALLOWED
    assert spotify.original_verdict is Verdict.ALLOWED
    assert spotify.overridden_by_human is True
    assert spotify.reviewer_note == "impersonation"
    assert soundcloud.overridden_by_human is False
    assert soundcloud.original_verdict is None


async def test_reject(graph):
    await start(graph)
    state = await resume(graph, {"action": "reject", "comment": "sources outdated"})
    assert state["report"].status is ReportStatus.REJECTED
    assert state["report"].reviewer_comment == "sources outdated"


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ({"action": "maybe"}, "action"),
        ("approve", "invalid review decision"),
        ({"action": "edit"}, "needs at least one override"),
        ({"action": "approve",
          "overrides": [{"platform": "spotify", "verdict": "allowed", "note": "n"}]},
         "only allowed with action 'edit'"),
        ({"action": "edit", "comment": "c",
          "overrides": [{"platform": "deezer", "verdict": "allowed", "note": "n"}]},
         "not in the report"),
        ({"action": "edit", "comment": "c",
          "overrides": [{"platform": "spotify", "verdict": "allowed"}]},
         "note"),
        ({"action": "edit", "comment": "c",
          "overrides": [{"platform": "spotify", "verdict": "allowed", "note": "   "}]},
         "at least 1 character"),
        ({"action": "reject"}, "needs a reason"),
        ({"action": "edit",
          "overrides": [{"platform": "spotify", "verdict": "allowed", "note": "n"}]},
         "needs a reason in the comment"),
        ({"action": "edit", "comment": "  ",
          "overrides": [{"platform": "spotify", "verdict": "allowed", "note": "n"}]},
         "needs a reason in the comment"),
        ({"action": "reject", "comment": "   "}, "needs a reason"),
        ({"action": "approve", "surprise": 1}, "surprise"),
    ],
)
async def test_invalid_resume_value_is_an_error(graph, value, message):
    await start(graph)
    output = await resume(graph, value)
    # No silent default: the run pauses again with the same draft and a clear error.
    payload = output["__interrupt__"][0].value
    assert message in payload["error"]
    assert Report.model_validate(payload["report"]).status is ReportStatus.DRAFT
    paused = await graph.aget_state(CONFIG)
    assert paused.next == ("human_review",)
    assert "review" not in paused.values
    # The thread is not stuck: a valid decision afterwards still finalizes the report.
    state = await resume(graph, {"action": "approve"})
    assert state["report"].status is ReportStatus.APPROVED
