"""Monetization conditions: schema rules, the consistency check of the code, the report copy.
No API calls; the chunk lookup is replaced by a dict."""

import pytest
from pydantic import ValidationError

from music_rights_agent.graph import checks
from music_rights_agent.graph.nodes import report as report_node
from music_rights_agent.graph.prompts import CHECK_SYSTEM_PROMPT, FIXED_SYSTEM_PROMPT
from music_rights_agent.schemas.report import CONDITION_MAX_LENGTH, Citation, Finding, Verdict
from music_rights_agent.schemas.track import TrackInput

CHUNK_ID = "suno_terms::7"
CHUNK_TEXT = (
    "You agree not to remove, alter, obscure or circumvent any fingerprint, watermark or "
    "metadata Suno appends to an Output for the purpose of concealing its provenance."
)
REAL_QUOTE = "You agree not to remove, alter, obscure or circumvent any fingerprint, watermark"
INVENTED_QUOTE = "Pro users may remove the watermark whenever they like to."
CONDITION = "Keep Suno's watermark and metadata on the track."
TRACK = TrackInput(title="Song", artist="Artist", ai_tool="suno", target_platforms=["spotify"],
                   monetize=True)


@pytest.fixture(autouse=True)
def fake_chunks(monkeypatch):
    monkeypatch.setattr(
        checks, "get_chunk_texts", lambda ids: {i: CHUNK_TEXT for i in ids if i == CHUNK_ID}
    )


def citation(quote: str = REAL_QUOTE) -> Citation:
    return Citation(chunk_id=CHUNK_ID, file="suno_terms.md", url="https://suno.com/terms",
                    quote=quote)


def finding(monetization: str, conditions: list[str], quote: str = REAL_QUOTE, **extra) -> Finding:
    return Finding(
        check="license", verdict=Verdict.ALLOWED_WITH_CONDITIONS, reasoning="r",
        monetization=monetization, monetization_note="m", monetization_conditions=conditions,
        citations=[citation(quote)], **extra,
    )


# ---- schema --------------------------------------------------------------------------------

def test_conditions_need_a_citation() -> None:
    with pytest.raises(ValidationError, match="conditions need at least one citation"):
        Finding(check="license", verdict=Verdict.UNCLEAR, reasoning="r", monetization="unclear",
                monetization_note="m", monetization_conditions=[CONDITION])

    assert finding("conditional", [CONDITION]).monetization_conditions == [CONDITION]


def test_a_condition_is_trimmed_and_cannot_be_empty_or_very_long() -> None:
    assert finding("conditional", ["  Keep the watermark.  "]).monetization_conditions == [
        "Keep the watermark."
    ]
    for bad in ("", "   ", "x" * 301):
        with pytest.raises(ValidationError):
            finding("conditional", [bad])


def test_the_model_sees_the_length_limit_and_that_a_condition_is_not_a_pasted_quote() -> None:
    """A condition over the limit is rejected and the model must answer again (25-60 s). In the
    trace of 2026-12-04 the model pasted verbatim quotes here, twice, and the check timed out."""
    item = Finding.model_json_schema()["properties"]["monetization_conditions"]["items"]

    assert item["maxLength"] == CONDITION_MAX_LENGTH == 300
    assert "own words" in item["description"] and "quote" in item["description"]
    assert finding("conditional", ["x" * CONDITION_MAX_LENGTH]).monetization_conditions
    with pytest.raises(ValidationError, match="at most 300 characters"):
        finding("conditional", ["x" * (CONDITION_MAX_LENGTH + 1)])


@pytest.mark.parametrize("prompt", [CHECK_SYSTEM_PROMPT, FIXED_SYSTEM_PROMPT],
                         ids=["agent", "fixed"])
def test_both_prompts_ask_for_a_short_own_words_condition_and_no_pasted_quote(prompt) -> None:
    text = " ".join(prompt.split())

    assert "at most 200 characters" in text  # below the 300 of the schema, so there is margin
    assert "in your own words" in text
    assert "Never paste the quote into this field" in text
    assert "taken from a quote you cite" not in text  # the old wording that invited copying


def test_conditions_default_to_none_and_the_original_value_is_hidden_from_the_model() -> None:
    props = Finding.model_json_schema()["properties"]

    assert "monetization_conditions" in props
    assert "original_monetization" not in props  # set by code only
    assert finding("allowed", []).monetization_conditions == []
    assert finding("allowed", []).original_monetization is None


# ---- the consistency check -----------------------------------------------------------------

@pytest.mark.parametrize(
    ("monetization", "conditions", "expected"),
    [("allowed", [CONDITION], "conditional"), ("conditional", [], "unclear")],
)
def test_the_two_inconsistent_combinations_are_corrected(monetization, conditions, expected):
    result = checks.reconcile_monetization(finding(monetization, conditions))

    assert result.monetization == expected
    assert result.original_monetization == monetization  # what the model said
    assert result.monetization_note.startswith("m [Set to ")


@pytest.mark.parametrize(
    ("monetization", "conditions"),
    [("allowed", []), ("conditional", [CONDITION]), ("not_allowed", [CONDITION]),
     ("not_allowed", []), ("unclear", [CONDITION]), ("unclear", [])],
)
def test_every_other_combination_stays_as_the_model_said(monetization, conditions):
    original = finding(monetization, conditions)

    assert checks.reconcile_monetization(original) == original
    assert original.original_monetization is None


def test_the_first_original_value_is_kept_and_a_second_pass_changes_nothing() -> None:
    first = checks.reconcile_monetization(finding("allowed", [CONDITION]))
    again = checks.reconcile_monetization(first)

    assert again == first and again.monetization_note.count("[Set to") == 1
    preset = finding("allowed", [CONDITION], original_monetization="not_allowed")
    assert checks.reconcile_monetization(preset).original_monetization == "not_allowed"


def test_a_verdict_is_never_touched_by_the_monetization_check() -> None:
    result = checks.reconcile_monetization(finding("conditional", []))

    assert result.verdict is Verdict.ALLOWED_WITH_CONDITIONS and result.reasoning == "r"
    assert result.monetization_conditions == [] and result.citations == [citation()]


def test_unverifiable_quotes_clear_the_conditions_and_keep_the_models_value() -> None:
    result = checks.verify_citations(finding("conditional", [CONDITION], quote=INVENTED_QUOTE))

    assert result.monetization == "unclear" and result.monetization_conditions == []
    assert result.original_monetization == "conditional"
    assert checks.reconcile_monetization(result) == result  # unclear stays unclear


def test_verified_quotes_keep_the_conditions() -> None:
    result = checks.reconcile_monetization(
        checks.verify_citations(finding("allowed", [CONDITION]))
    )

    assert result.monetization == "conditional"
    assert result.monetization_conditions == [CONDITION]
    assert result.original_monetization == "allowed"


# ---- report --------------------------------------------------------------------------------

def test_the_report_copies_the_conditions_and_the_original_value() -> None:
    adjusted = checks.reconcile_monetization(finding("allowed", [CONDITION]))

    result = report_node._check_result(adjusted, TRACK, {})

    assert result.monetization == "conditional"
    assert result.monetization_conditions == [CONDITION]
    assert result.original_monetization == "allowed"
    plain = report_node._check_result(finding("not_allowed", []), TRACK, {})
    assert plain.monetization_conditions == [] and plain.original_monetization is None
