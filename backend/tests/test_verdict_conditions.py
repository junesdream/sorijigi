"""Verdict vs. required actions: the consistency check of the code, the report copy, the prompt
rules and the label of ai_persona_multi. No API calls; the chunk lookup is replaced by a dict."""

from pathlib import Path

import pytest

from music_rights_agent.graph import checks
from music_rights_agent.graph.nodes import report as report_node
from music_rights_agent.graph.prompts import CHECK_SYSTEM_PROMPT
from music_rights_agent.schemas.eval import EvalCase
from music_rights_agent.schemas.report import Citation, Finding, Verdict
from music_rights_agent.schemas.track import TrackInput

CHUNK_ID = "youtube_altered_content::3"
CHUNK_TEXT = "We require creators to disclose AI-generated or altered content that seems realistic."
REAL_QUOTE = "We require creators to disclose AI-generated or altered content"
INVENTED_QUOTE = "Creators never have to tell anyone that a song was made with AI."
ACTION = "Set 'AI use' to Yes in YouTube Studio."
TRACK = TrackInput(title="Song", artist="Artist", ai_tool="suno",
                   target_platforms=["youtube_channel"], monetize=True)
CASES = Path(__file__).parents[1] / "evals" / "cases"


@pytest.fixture(autouse=True)
def fake_chunks(monkeypatch):
    monkeypatch.setattr(
        checks, "get_chunk_texts", lambda ids: {i: CHUNK_TEXT for i in ids if i == CHUNK_ID}
    )


def finding(verdict: Verdict, actions: list[str], quote: str = REAL_QUOTE, **extra) -> Finding:
    citation = Citation(chunk_id=CHUNK_ID, file="youtube_altered_content.md",
                        url="https://support.google.com/youtube", quote=quote)
    return Finding(
        check="youtube_channel", verdict=verdict, reasoning="r", required_actions=actions,
        monetization="allowed", monetization_note="m", citations=[citation], **extra,
    )


# ---- the consistency check -----------------------------------------------------------------

def test_allowed_with_required_actions_becomes_allowed_with_conditions() -> None:
    result = checks.reconcile_verdict(finding(Verdict.ALLOWED, [ACTION]))

    assert result.verdict is Verdict.ALLOWED_WITH_CONDITIONS
    assert result.original_verdict is Verdict.ALLOWED  # what the model said
    assert result.reasoning == "r" + checks.ACTIONS_NOTE
    assert result.required_actions == [ACTION]


@pytest.mark.parametrize(
    ("verdict", "actions"),
    [(Verdict.ALLOWED, []), (Verdict.ALLOWED_WITH_CONDITIONS, [ACTION]),
     (Verdict.ALLOWED_WITH_CONDITIONS, []), (Verdict.NOT_ALLOWED, [ACTION]),
     (Verdict.NOT_ALLOWED, []), (Verdict.UNCLEAR, [ACTION]), (Verdict.UNCLEAR, [])],
)
def test_every_other_combination_stays_as_the_model_said(verdict, actions) -> None:
    original = finding(verdict, actions) if verdict is not Verdict.UNCLEAR else Finding(
        check="youtube_channel", verdict=verdict, reasoning="r", required_actions=actions,
        monetization="unclear", monetization_note="m",
    )

    assert checks.reconcile_verdict(original) == original
    assert original.original_verdict is None


def test_the_first_original_verdict_is_kept_and_a_second_pass_changes_nothing() -> None:
    first = checks.reconcile_verdict(finding(Verdict.ALLOWED, [ACTION]))
    again = checks.reconcile_verdict(first)

    assert again == first and again.reasoning.count("[Set to") == 1
    preset = finding(Verdict.ALLOWED, [ACTION], original_verdict=Verdict.UNCLEAR)
    assert checks.reconcile_verdict(preset).original_verdict is Verdict.UNCLEAR


def test_the_verdict_check_does_not_touch_the_monetization_fields() -> None:
    before = finding(Verdict.ALLOWED, [ACTION], monetization_conditions=["Keep the metadata."])

    after = checks.reconcile_verdict(before)

    assert after.monetization == before.monetization == "allowed"  # that is reconcile_monetization
    assert after.monetization_conditions == before.monetization_conditions
    assert after.original_monetization is None


def test_both_checks_together_correct_each_field_and_keep_both_originals() -> None:
    both = finding(Verdict.ALLOWED, [ACTION], monetization_conditions=["Keep the metadata."])

    result = checks.reconcile_verdict(checks.reconcile_monetization(both))

    assert (result.verdict, result.monetization) == (Verdict.ALLOWED_WITH_CONDITIONS, "conditional")
    assert (result.original_verdict, result.original_monetization) == (Verdict.ALLOWED, "allowed")


def test_unverifiable_quotes_keep_the_models_verdict_as_the_original() -> None:
    result = checks.verify_citations(finding(Verdict.ALLOWED, [ACTION], quote=INVENTED_QUOTE))

    assert result.verdict is Verdict.UNCLEAR and result.original_verdict is Verdict.ALLOWED
    assert checks.reconcile_verdict(result) == result  # unclear stays unclear


def test_the_original_verdict_is_hidden_from_the_models_schema() -> None:
    props = Finding.model_json_schema()["properties"]

    assert "required_actions" in props and "original_verdict" not in props
    assert finding(Verdict.ALLOWED, []).original_verdict is None


# ---- report --------------------------------------------------------------------------------

def test_the_report_copies_the_model_verdict_without_touching_the_review_fields() -> None:
    adjusted = checks.reconcile_verdict(finding(Verdict.ALLOWED, [ACTION]))

    result = report_node._check_result(adjusted, TRACK, {})

    assert result.verdict is Verdict.ALLOWED_WITH_CONDITIONS
    assert result.model_verdict is Verdict.ALLOWED and result.obligations == [ACTION]
    assert result.original_verdict is None and result.overridden_by_human is False
    assert report_node._check_result(finding(Verdict.ALLOWED, []), TRACK, {}).model_verdict is None


# ---- prompt and label ----------------------------------------------------------------------

def test_the_prompt_asks_for_two_searches_one_about_money_and_reads_the_distributor_field() -> None:
    assert "Search at least twice" in CHECK_SYSTEM_PROMPT
    assert "specifically for what the policy says about earning" in CHECK_SYSTEM_PROMPT
    assert 'field "distributor"' in CHECK_SYSTEM_PROMPT  # the field, not the notes (P8.2h)
    assert "Never take a distributor from the notes" in CHECK_SYSTEM_PROMPT


def test_the_prompt_keeps_upload_duties_in_the_verdict_and_money_duties_in_conditions() -> None:
    assert "required_actions holds nothing else" in CHECK_SYSTEM_PROMPT
    assert "Upload or publishing duties" in CHECK_SYSTEM_PROMPT
    assert "only duties tied to EARNING money" in CHECK_SYSTEM_PROMPT


def test_ai_persona_multi_spotify_is_labeled_allowed_because_the_badge_is_voluntary() -> None:
    case = EvalCase.model_validate_json((CASES / "ai_persona_multi.json").read_text("utf-8"))

    expected = case.expected["spotify"]

    assert expected.verdict == "allowed" and expected.expected_monetization == "allowed"
