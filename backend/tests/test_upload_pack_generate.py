"""Upload pack generation with a scripted model: one structured call, the code check, no API."""

import pytest
from langchain_core.messages import AIMessage
from scripted_model import ScriptedModel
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
    "disclosure_entry_ids": ["spotify.o1"],
    "checklist_entry_ids": ["spotify.o1", "license.o1"],
}


def answer(*entries: dict, cost: float | None = None) -> AIMessage:
    metadata = {"token_usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": cost}}
    return AIMessage(
        content="",
        tool_calls=[{"name": "UploadPackDraft", "id": "p1", "args": {"platforms": list(entries)}}],
        response_metadata=metadata if cost is not None else {},
    )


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
    assert [i.check for i in spotify.checklist] == ["spotify", "license"]
    assert [i.text for i in spotify.checklist] == [OBLIGATION, LICENSE_OBLIGATION]  # exact text
    assert spotify.ai_disclosure.startswith("The instrumental")
    assert pack.removed_items == 0 and pack.run_id == "r1"
    assert pack.disclaimer == "Not legal advice."
    assert "## Spotify" in pack.markdown and f"- [ ] {OBLIGATION}" in pack.markdown


async def test_platforms_that_cannot_get_a_pack_are_listed_with_a_reason(use_model) -> None:
    use_model(answer(GOOD_ENTRY))

    pack = await build_upload_pack("r1", make_report())

    assert {s.platform for s in pack.skipped} == {
        Platform.APPLE_MUSIC, Platform.SOUNDCLOUD, Platform.DEEZER
    }
    assert "## Not included" in pack.markdown


async def test_ids_that_are_not_in_the_report_are_removed_and_counted(use_model) -> None:
    ids = [*GOOD_ENTRY["checklist_entry_ids"], "spotify.o9", "apple_music.o1"]
    use_model(answer({**GOOD_ENTRY, "checklist_entry_ids": ids}))

    pack = await build_upload_pack("r1", make_report())

    assert [i.id for i in pack.platforms[0].checklist] == ["spotify.o1", "license.o1"]
    assert pack.removed_items == 2
    assert "Use a paid plan" not in pack.markdown


async def test_a_paraphrase_of_the_model_never_reaches_the_pack(use_model) -> None:
    use_model(answer({**GOOD_ENTRY, "checklist_entry_ids": ["spotify.o1"]}))

    pack = await build_upload_pack("r1", make_report())

    assert pack.platforms[0].checklist[0].text == OBLIGATION  # copied from the report by code


async def test_the_model_sees_the_findings_first_and_the_track_last_without_its_notes(
    use_model,
) -> None:
    model = use_model(answer(GOOD_ENTRY))

    await build_upload_pack("r1", make_report())

    system, report, track = model.seen[0]
    assert system == PACK_SYSTEM_PROMPT
    assert report.startswith("Final report:") and OBLIGATION in report
    assert '"id": "spotify.o1"' in report and '"id": "license.m1"' in report
    assert "apple_music" not in report  # not allowed: no findings of it are sent
    assert "<track>" in track and '"ai_tool": "suno"' in track
    assert all(NOTES not in text for text in (system, report, track))  # notes are never sent


async def test_an_invalid_draft_goes_back_to_the_model_once_for_a_correction(use_model) -> None:
    model = use_model(answer({"platform": "tidal"}), answer(GOOD_ENTRY))

    pack = await build_upload_pack("r1", make_report())

    assert model.calls == 2
    assert pack.platforms and any("error" in text.lower() for text in model.seen[1])


async def test_a_platform_without_a_disclosure_goes_back_to_the_model(use_model) -> None:
    no_disclosure = {"platform": "spotify", "checklist_entry_ids": ["spotify.o1"]}
    model = use_model(answer(no_disclosure), answer(GOOD_ENTRY))

    pack = await build_upload_pack("r1", make_report())

    assert model.calls == 2 and pack.platforms[0].ai_disclosure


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
