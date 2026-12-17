"""The language of a run (en / de / ko): the request field, the instruction to the model, the fixed
notes the code writes, the catalog default and the upload pack. No model, no network.

English is the default and what every eval sends: its message and notes stay exactly as before.
"""

import string

import pytest
from langchain_core.messages import AIMessage
from pydantic import ValidationError
from scripted_model import ScriptedModel
from upload_pack_helpers import make_report

from music_rights_agent import notes
from music_rights_agent.api.catalog_csv import parse_catalog_csv
from music_rights_agent.config import Settings
from music_rights_agent.graph import agent, checks
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import report as report_node
from music_rights_agent.graph.prompts import build_check_message, language_instruction
from music_rights_agent.schemas.report import CHECK_ERROR_MAX_LENGTH, Citation, Finding, Verdict
from music_rights_agent.schemas.track import Language, TrackInput
from music_rights_agent.upload_pack import generate
from music_rights_agent.upload_pack.generate import build_upload_pack
from music_rights_agent.upload_pack.markdown import render_markdown
from music_rights_agent.upload_pack.prompts import build_messages
from music_rights_agent.upload_pack.select import split_platforms, usable_results

BASE = {"title": "Song", "artist": "Artist", "ai_tool": "suno", "monetize": True,
        "target_platforms": ["spotify"]}
LANGUAGES = list(Language)


def track(language: str = "en", **values) -> TrackInput:
    return TrackInput(**{**BASE, "language": language, **values})


# --- the request field -----------------------------------------------------------------------


def test_the_language_defaults_to_english_and_only_takes_the_three_languages() -> None:
    assert TrackInput(**BASE).language is Language.EN
    assert [track(code).language.value for code in ("en", "de", "ko")] == ["en", "de", "ko"]
    with pytest.raises(ValidationError):
        track("fr")


# --- the instruction to the model ------------------------------------------------------------


def test_the_english_message_is_the_one_the_evals_always_sent() -> None:
    message = build_check_message("spotify", track("en"))

    assert "Output language" not in message and '"language"' not in message
    assert build_check_message("spotify", track("en")) == build_check_message(
        "spotify", TrackInput(**BASE)
    )


@pytest.mark.parametrize("code, name", [("de", "German"), ("ko", "Korean")])
def test_another_language_adds_one_instruction_and_keeps_quotes_in_the_original(code, name):
    message = build_check_message("spotify", track(code))

    assert f"in {name}" in message and "never translate a quote" in message
    assert '"language"' not in message  # an instruction, not track data
    for field in ("reasoning", "required_actions", "monetization_note", "monetization_conditions"):
        assert field in message
    # the rest of the message is the English one, untouched
    assert message.replace(language_instruction(Language(code)), "") == build_check_message(
        "spotify", track("en")
    )


def test_the_language_is_never_in_the_track_json_of_any_check() -> None:
    for check in ("license", "spotify", "youtube_music_cid"):
        assert '"language"' not in build_check_message(check, track("ko"))


# --- the fixed notes of the code -------------------------------------------------------------


def placeholders(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


def test_every_note_exists_in_every_language_with_the_same_placeholders() -> None:
    for key, by_language in notes.TEXTS.items():
        assert set(by_language) == set(Language), key
        assert all(by_language.values()), key
        assert len({frozenset(placeholders(t)) for t in by_language.values()}) == 1, key


def test_the_english_notes_are_the_texts_the_code_always_wrote() -> None:
    assert checks.UNVERIFIED_NOTE == (
        " [Set to unclear: none of the cited quotes could be verified in the policy text.]"
    )
    assert checks.ACTIONS_NOTE == (
        " [Set to allowed_with_conditions: the finding lists required actions.]"
    )
    assert agent.FAILED_NOTE == "The check could not be completed."
    assert report_node.NOT_CHECKED_NOTE == "not checked: budget limit"
    assert notes.text("timeout", seconds="120") == "Check stopped: timed out after 120 s."
    assert notes.text("no_answer") == "Check failed: the model returned no structured answer."


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_note_that_becomes_a_check_error_fits_the_report_field(language) -> None:
    values = {"seconds": "120", "limit": 8, "count": 2, "attempt": 3, "total": 3}
    for key in ("failed", "timeout", "model_limit", "tool_limit", "no_answer", "refused",
                "not_checked"):
        assert len(notes.text(key, language, **values)) <= CHECK_ERROR_MAX_LENGTH, key
    suffix = (notes.text("retry_many", language, count=2),
              notes.text("node_attempt", language, attempt=3, total=3))
    assert len(notes.text("failed", language) + " ".join(suffix)) < CHECK_ERROR_MAX_LENGTH // 2


def finding(**values) -> Finding:
    cited = Citation(chunk_id="c1", file="f.md", url="https://x", quote="q")
    data = {"check": "spotify", "verdict": Verdict.ALLOWED, "reasoning": "r",
            "monetization": "allowed", "monetization_note": "m", "citations": [cited]}
    return Finding(**(data | values))


def test_the_reconcile_notes_follow_the_language_and_default_to_english() -> None:
    with_actions = finding(required_actions=["Label it"])

    assert checks.reconcile_verdict(with_actions).reasoning == "r" + checks.ACTIONS_NOTE
    german = checks.reconcile_verdict(with_actions, Language.DE)
    assert german.verdict is Verdict.ALLOWED_WITH_CONDITIONS
    assert german.reasoning == "r" + notes.text("actions", Language.DE)
    korean = checks.reconcile_monetization(finding(monetization="conditional"), Language.KO)
    assert korean.monetization == "unclear"
    assert korean.monetization_note == "m" + notes.text("no_condition", Language.KO)


def test_an_unverifiable_quote_is_downgraded_with_a_note_in_the_language(monkeypatch) -> None:
    monkeypatch.setattr(checks, "get_chunk_texts", lambda ids: {i: "some other text" for i in ids})
    cited = finding(citations=[Citation(
        chunk_id="c1", file="f.md", url="https://x", quote="a quote that is not in the text at all",
    )])

    result = checks.verify_citations(cited, Language.KO)

    assert result.verdict is Verdict.UNCLEAR
    assert result.reasoning.endswith(notes.text("unverified", Language.KO))
    assert checks.verify_citations(cited).reasoning.endswith(checks.UNVERIFIED_NOTE)


# --- run_check: a stopped check says why in the run's language -------------------------------


class FakeAgent:
    def __init__(self, behaviour):
        self.behaviour = behaviour

    async def ainvoke(self, _input):
        return await self.behaviour()


@pytest.fixture
def fake_agent(monkeypatch):
    def install(behaviour, **settings):
        monkeypatch.setattr(agent, "get_settings", lambda: Settings(_env_file=None, **settings))
        monkeypatch.setattr(agent, "_check_agent", lambda sources: FakeAgent(behaviour))

    return install


async def stopped(behaviour, language, fake_agent, **settings) -> dict:
    fake_agent(behaviour, **settings)
    return await agent.run_check("spotify", ["spotify"], track(language))


async def test_a_timeout_names_its_reason_in_the_run_language(fake_agent) -> None:
    async def slow():
        raise TimeoutError

    update = await stopped(slow, "de", fake_agent, node_timeout_s=7)

    (found,) = update["findings"]
    assert found.reasoning == notes.text("timeout", Language.DE, seconds="7")
    assert update["errors"] == [f"spotify: {found.reasoning}"]
    assert "Zeitüberschreitung" in found.reasoning


async def test_a_missing_answer_and_a_provider_refusal_follow_the_language(fake_agent) -> None:
    async def nothing():
        return {"messages": []}

    async def refused():
        message = AIMessage(content="no", response_metadata={"finish_reason": "content_filter"})
        return {"messages": [message]}

    missing = await stopped(nothing, "ko", fake_agent)
    blocked = await stopped(refused, "ko", fake_agent)

    assert missing["findings"][0].reasoning == notes.text("no_answer", Language.KO)
    assert blocked["findings"][0].reasoning == notes.text("refused", Language.KO)
    assert missing["findings"][0].verdict is Verdict.UNCLEAR  # still only a downgrade


async def test_an_unexpected_failure_keeps_its_type_and_a_fixed_text_in_the_language(fake_agent):
    async def broken():
        raise RuntimeError("Error code: 402 key sk-or-v1-abc123")

    update = await stopped(broken, "de", fake_agent)

    assert update["errors"] == [f"spotify: RuntimeError: {notes.text('failed', Language.DE)}"]
    assert "402" not in update["errors"][0] and "sk-or" not in update["errors"][0]


async def test_english_errors_are_unchanged(fake_agent) -> None:
    async def broken():
        raise RuntimeError("x")

    update = await stopped(broken, "en", fake_agent)

    assert update["errors"] == [f"spotify: RuntimeError: {agent.FAILED_NOTE}"]


# --- the report node and the license node ----------------------------------------------------


def test_a_platform_skipped_by_the_budget_is_noted_in_the_language() -> None:
    result = report_node._not_checked("deezer", track("de"))

    assert result.reasoning == result.error == notes.text("not_checked", Language.DE)
    assert report_node._not_checked("deezer", track("en")).error == report_node.NOT_CHECKED_NOTE


async def test_a_tool_without_terms_is_noted_in_the_language() -> None:
    state = {"track": track("ko", ai_tool="other")}

    update = await license_node.license_check(state)

    (found,) = update["findings"]
    assert found.reasoning == found.monetization_note == notes.text("no_terms", Language.KO)


# --- the catalog ------------------------------------------------------------------------------


def csv(*lines: str) -> bytes:
    return "\n".join(lines).encode()


def test_catalog_rows_take_the_language_of_the_upload_unless_they_have_their_own() -> None:
    data = csv("title,artist,ai_tool,target_platforms,monetize,language",
               "A,X,suno,spotify,true,", "B,Y,suno,spotify,true,ko")

    tracks = parse_catalog_csv(data, Language.DE)

    assert [t.language for t in tracks] == [Language.DE, Language.KO]


def test_a_catalog_without_a_language_stays_english() -> None:
    [one] = parse_catalog_csv(csv("title,artist,ai_tool,target_platforms,monetize",
                                  "A,X,suno,spotify,true"))

    assert one.language is Language.EN


# --- the upload pack --------------------------------------------------------------------------


def report_in(language: str):
    report = make_report()
    return report.model_copy(update={"track": report.track.model_copy(
        update={"language": Language(language)})})


def test_the_pack_message_asks_for_the_disclosure_in_the_language_only_when_not_english() -> None:
    def messages(language):
        report = report_in(language)
        eligible, _ = split_platforms(report)
        return "\n".join(m.content for m in build_messages(report, eligible,
                                                           usable_results(report)))

    assert "Output language" not in messages("en")
    korean = messages("ko")
    assert "write every ai_disclosure in Korean" in korean
    assert '"language"' not in korean


def test_the_reasons_for_a_platform_without_pack_follow_the_language() -> None:
    _, skipped = split_platforms(report_in("de"))

    assert {s.reason for s in skipped} == {
        notes.text("pack_not_allowed", Language.DE),
        notes.text("pack_not_finished", Language.DE),
        notes.text("pack_not_in_report", Language.DE),
    }
    _, english = split_platforms(report_in("en"))
    assert "the final verdict is not allowed: fix the required actions of the report first" in {
        s.reason for s in english}


@pytest.fixture
def pack_model(monkeypatch):
    model = ScriptedModel(script=[AIMessage(content="", tool_calls=[{
        "name": "UploadPackDraft", "id": "p1", "args": {"platforms": [{
            "platform": "spotify", "ai_disclosure": "Das Instrumental stammt von Suno.",
            "disclosure_entry_ids": ["spotify.o1"], "checklist_entry_ids": ["spotify.o1"],
        }]},
    }])])
    settings = lambda: Settings(_env_file=None, retry_initial_delay_s=0)  # noqa: E731
    monkeypatch.setattr(generate, "get_llm", lambda: model)
    monkeypatch.setattr(generate, "get_settings", settings)
    monkeypatch.setattr(agent, "get_settings", settings)
    generate._pack_agent.cache_clear()
    yield model
    generate._pack_agent.cache_clear()


async def test_the_markdown_of_a_german_pack_is_german_with_the_quote_untouched(pack_model):
    pack = await build_upload_pack("r1", report_in("de"))

    markdown = pack.markdown
    assert markdown.startswith("# Upload-Paket: Song von Artist")
    assert "Keine Rechtsberatung." in markdown and "## Nicht enthalten" in markdown
    assert "### KI-Kennzeichnung (zum Kopieren)" in markdown
    assert "- [ ] Label the AI-generated parts with AI credits" in markdown  # the report's text
    assert "Prüfung Spotify, erforderliche Maßnahme" in markdown
    assert "Final verdict" not in markdown
    assert any("Output language" in part for part in pack_model.seen[0])


async def test_the_english_markdown_is_what_it_was(pack_model) -> None:
    report = report_in("en")
    pack = await build_upload_pack("r1", report)

    assert pack.markdown.startswith("# Upload pack: Song by Artist\n\n_Not legal advice._\n")
    assert "Final verdict: Allowed with conditions" in pack.markdown
    assert "From the Spotify check, required action" in pack.markdown
    assert pack.markdown == render_markdown(pack, report.track)
