import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from music_rights_agent.schemas.eval import EvalCase, ExpectedCheck
from music_rights_agent.schemas.report import Citation, Finding, Report, Verdict
from music_rights_agent.schemas.track import TrackInput

BACKEND = Path(__file__).resolve().parents[1]
CASES_DIR = BACKEND / "evals" / "cases"
POLICIES_DIR = BACKEND / "data" / "policies"
CASE_FILES = sorted(CASES_DIR.glob("*.json"))

VALID = {
    "title": "Song",
    "artist": "Artist",
    "ai_tool": "suno",
    "plan_at_generation": "pro",
    "official_download": True,
    "ai_parts": ["vocals", "instrumental"],
    "human_parts": ["lyrics"],
    "target_platforms": ["spotify", "youtube_channel"],
    "monetize": True,
}
CITATION = {"chunk_id": "suno_terms::3", "file": "suno_terms.md", "url": "https://x", "quote": "q"}


def test_valid_track_and_defaults():
    track = TrackInput.model_validate(VALID)
    assert track.notes == ""
    assert track.is_remix is False
    assert track.voice_clone_of_other_person is False


@pytest.mark.parametrize(
    "change",
    [
        {"target_platforms": []},
        {"target_platforms": ["tidal"]},
        {"target_platforms": ["spotify", "spotify"]},
        {"ai_tool": "chatgpt"},
        {"plan_at_generation": "basic"},
        {"ai_parts": ["drums"]},
        {"notes": "x" * 1001},
        {"ai_tool_other_name": "Other Tool"},  # only allowed with ai_tool == "other"
        {"ai_tool": "none"},  # ai_parts must then be empty
        {"unexpected_field": 1},
        {"title": ""},
    ],
)
def test_invalid_track(change):
    with pytest.raises(ValidationError):
        TrackInput.model_validate({**VALID, **change})


def test_missing_monetize_is_invalid():
    data = {k: v for k, v in VALID.items() if k != "monetize"}
    with pytest.raises(ValidationError):
        TrackInput.model_validate(data)


def test_other_tool_name_and_long_notes_ok():
    track = TrackInput.model_validate(
        {**VALID, "ai_tool": "other", "ai_tool_other_name": "Tool", "notes": "x" * 1000}
    )
    assert track.ai_tool_other_name == "Tool"


MONETIZATION_VALUES = {"allowed", "conditional", "not_allowed", "unclear"}
UNCLEAR_MONEY = {"monetization": "unclear", "monetization_note": "n"}


def test_finding_needs_citation_unless_unclear():
    with pytest.raises(ValidationError):
        Finding(check="license", verdict="allowed", reasoning="r", **UNCLEAR_MONEY)
    unclear = Finding(check="license", verdict="unclear", reasoning="r", **UNCLEAR_MONEY)
    assert unclear.citations == []
    finding = Finding(
        check="spotify", verdict="allowed", reasoning="r", citations=[CITATION], **UNCLEAR_MONEY
    )
    assert finding.citations[0] == Citation(**CITATION)


def test_finding_monetization_rules():
    base = {"check": "license", "verdict": "unclear", "reasoning": "r", "monetization_note": "n"}
    with pytest.raises(ValidationError):  # decided monetization needs a citation
        Finding(**base, monetization="allowed")
    with pytest.raises(ValidationError):  # unknown value
        Finding(**base, monetization="maybe", citations=[CITATION])
    with pytest.raises(ValidationError):  # field is required
        Finding(check="license", verdict="unclear", reasoning="r")
    assert Finding(**base, monetization="conditional", citations=[CITATION]).monetization == (
        "conditional"
    )


def test_finding_rejects_unknown_check():
    with pytest.raises(ValidationError):
        Finding(check="tidal", verdict="unclear", reasoning="r", **UNCLEAR_MONEY)


def test_expected_check_monetization_label_and_status_go_together():
    base = {"verdict": "allowed", "key_action": "a"}
    with pytest.raises(ValidationError):
        ExpectedCheck(**base, expected_monetization="allowed")
    with pytest.raises(ValidationError):
        ExpectedCheck(**base, monetization_label_status="draft")
    label = ExpectedCheck(
        **base, expected_monetization="allowed", monetization_label_status="draft"
    )
    assert label.monetization_label_status == "draft"


def test_report_default_disclaimer():
    report = Report(track=TrackInput.model_validate(VALID))
    assert report.disclaimer == "Not legal advice."
    assert report.status == "draft"
    with pytest.raises(ValidationError):
        Report(track=TrackInput.model_validate(VALID), disclaimer="Legal advice.")


def test_there_are_18_cases():
    assert len(CASE_FILES) == 18


@pytest.mark.parametrize("path", CASE_FILES, ids=lambda p: p.stem)
def test_case_file(path):
    case = json.loads(path.read_text(encoding="utf-8"))
    assert case["id"] == path.stem
    assert case["description"]
    EvalCase.model_validate(case)
    track = TrackInput.model_validate(case["input"])
    expected = case["expected"]
    assert set(expected) == {"license"} | {p.value for p in track.target_platforms}
    for check, label in expected.items():
        verdict = Verdict(label["verdict"])
        assert label["key_action"], check
        evidence = label["evidence_file"]
        if verdict is not Verdict.UNCLEAR:
            assert evidence, f"{check}: a decided verdict needs an evidence_file"
        if evidence is not None:
            assert (POLICIES_DIR / evidence).is_file(), evidence
        assert label["expected_monetization"] in MONETIZATION_VALUES
        assert label["monetization_label_status"] in {"draft", "confirmed"}
