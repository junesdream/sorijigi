"""Upload pack generation with a scripted model: one structured call, the code check, no API."""

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field
from upload_pack_helpers import LICENSE_OBLIGATION, NOTES, OBLIGATION, make_report

from music_rights_agent.config import Settings
from music_rights_agent.graph import agent
from music_rights_agent.schemas.report import ReportStatus, Verdict
from music_rights_agent.schemas.track import Platform
from music_rights_agent.upload_pack import generate
from music_rights_agent.upload_pack.generate import UploadPackError, build_upload_pack
from music_rights_agent.upload_pack.prompts import PACK_SYSTEM_PROMPT

GOOD_ENTRY = {
    "platform": "spotify",
    "ai_disclosure": "The instrumental was made with Suno; the vocals are human.",
    "disclosure_sources": [{"check": "spotify", "quote": OBLIGATION}],
    "checklist": [
        {"text": "Add AI credits for the instrumental.",
         "source": {"check": "spotify", "quote": OBLIGATION}},
        {"text": "Credit Suno in the description.",
         "source": {"check": "license", "quote": LICENSE_OBLIGATION}},
    ],
}


def answer(*entries: dict, cost: float | None = None) -> AIMessage:
    metadata = {"token_usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": cost}}
    return AIMessage(
        content="",
        tool_calls=[{"name": "UploadPackDraft", "id": "p1", "args": {"platforms": list(entries)}}],
        response_metadata=metadata if cost is not None else {},
    )


class ScriptedModel(BaseChatModel):
    script: list
    calls: int = 0
    seen: list = Field(default_factory=list)  # message texts of every call
    bound: list = Field(default_factory=list)  # tool names offered to the model

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        self.bound = [getattr(t, "__name__", None) or getattr(t, "name", str(t)) for t in tools]
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls += 1
        self.seen.append([str(m.content) for m in messages])
        item = self.script[min(self.calls, len(self.script)) - 1]
        if isinstance(item, Exception):
            raise item
        return ChatResult(generations=[ChatGeneration(message=item)])


@pytest.fixture
def use_model(monkeypatch):
    """Installs a scripted model for the pack agent (and the settings without a .env file)."""
    def install(*script) -> ScriptedModel:
        model = ScriptedModel(script=list(script))
        settings = lambda: Settings(_env_file=None, retry_initial_delay_s=0)  # noqa: E731
        monkeypatch.setattr(generate, "get_llm", lambda: model)
        monkeypatch.setattr(generate, "get_settings", settings)
        monkeypatch.setattr(agent, "get_settings", settings)
        generate._pack_agent.cache_clear()
        return model

    yield install
    generate._pack_agent.cache_clear()


async def test_the_pack_is_built_from_one_model_call_with_verified_sources(use_model) -> None:
    model = use_model(answer(GOOD_ENTRY))

    pack = await build_upload_pack("r1", make_report())

    assert model.calls == 1 and model.bound == ["UploadPackDraft"]  # no search tool
    assert [p.platform for p in pack.platforms] == [Platform.SPOTIFY]
    spotify = pack.platforms[0]
    assert spotify.verdict is Verdict.ALLOWED_WITH_CONDITIONS
    assert [i.source.check for i in spotify.checklist] == ["spotify", "license"]
    assert pack.removed_items == 0 and pack.run_id == "r1"
    assert pack.disclaimer == "Not legal advice."
    assert "## Spotify" in pack.markdown and "Add AI credits" in pack.markdown


async def test_platforms_that_cannot_get_a_pack_are_listed_with_a_reason(use_model) -> None:
    use_model(answer(GOOD_ENTRY))

    pack = await build_upload_pack("r1", make_report())

    assert {s.platform for s in pack.skipped} == {
        Platform.APPLE_MUSIC, Platform.SOUNDCLOUD, Platform.DEEZER
    }
    assert "## Not included" in pack.markdown


async def test_items_without_a_verifiable_source_are_removed_and_counted(use_model) -> None:
    invented = {
        "text": "Upload a lyrics PDF.", "source": {"check": "spotify", "quote": "Lyrics PDF"}
    }
    use_model(answer({**GOOD_ENTRY, "checklist": [*GOOD_ENTRY["checklist"], invented]}))

    pack = await build_upload_pack("r1", make_report())

    assert len(pack.platforms[0].checklist) == 2
    assert pack.removed_items == 1
    assert "lyrics PDF" not in pack.markdown


async def test_the_model_sees_the_findings_first_and_the_track_last_without_its_notes(
    use_model,
) -> None:
    model = use_model(answer(GOOD_ENTRY))

    await build_upload_pack("r1", make_report())

    system, report, track = model.seen[0]
    assert system == PACK_SYSTEM_PROMPT
    assert report.startswith("Final report:") and OBLIGATION in report
    assert "apple_music" not in report  # not allowed: no findings of it are sent
    assert "<track>" in track and '"ai_tool": "suno"' in track
    assert all(NOTES not in text for text in (system, report, track))  # notes are never sent


async def test_an_invalid_draft_goes_back_to_the_model_once_for_a_correction(use_model) -> None:
    model = use_model(answer({"platform": "tidal"}), answer(GOOD_ENTRY))

    pack = await build_upload_pack("r1", make_report())

    assert model.calls == 2
    assert pack.platforms and any("error" in text.lower() for text in model.seen[1])


async def test_a_failing_model_call_raises_and_leaks_nothing(use_model) -> None:
    use_model(RuntimeError("provider said: key sk-secret"))

    with pytest.raises(UploadPackError) as caught:
        await build_upload_pack("r1", make_report())

    assert "sk-secret" not in str(caught.value)


async def test_without_a_platform_that_can_get_a_pack_there_is_no_model_call(use_model) -> None:
    model = use_model(answer(GOOD_ENTRY))
    report = make_report()
    report = report.model_copy(update={"checks": [report.checks[0], report.checks[2]]})

    pack = await build_upload_pack("r1", report)

    assert model.calls == 0
    assert pack.platforms == [] and len(pack.skipped) == 4
    assert pack.cost_usd == 0.0


async def test_the_cost_is_the_one_the_provider_reported(use_model) -> None:
    use_model(answer(GOOD_ENTRY, cost=0.004))

    pack = await build_upload_pack("r1", make_report(ReportStatus.EDITED))

    assert pack.cost_usd == pytest.approx(0.004)
