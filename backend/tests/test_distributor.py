"""The distributor field: schema, who sees it in the prompt, and the eval cases. No API calls."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from music_rights_agent.graph.prompts import CHECK_SYSTEM_PROMPT, build_check_message
from music_rights_agent.schemas.eval import EvalCase
from music_rights_agent.schemas.track import Distributor, TrackInput

CASES = Path(__file__).parents[1] / "evals" / "cases"
BASE = {"title": "Song", "artist": "Artist", "ai_tool": "suno", "monetize": True,
        "target_platforms": ["youtube_music_cid", "spotify"]}


def track(**extra) -> TrackInput:
    return TrackInput.model_validate({**BASE, **extra})


def case(case_id: str) -> EvalCase:
    return EvalCase.model_validate_json((CASES / f"{case_id}.json").read_text("utf-8"))


# ---- schema --------------------------------------------------------------------------------

def test_the_distributor_defaults_to_none() -> None:
    assert track().distributor is Distributor.NONE


@pytest.mark.parametrize("value", ["none", "amuse", "other"])
def test_the_three_values_are_accepted(value) -> None:
    assert track(distributor=value).distributor == value


@pytest.mark.parametrize("value", ["believe", "", "Amuse", None])
def test_any_other_value_is_rejected(value) -> None:
    with pytest.raises(ValidationError):
        track(distributor=value)


def test_a_stored_input_without_the_field_still_loads_and_the_value_survives_json() -> None:
    old = TrackInput.model_validate_json(
        '{"title": "S", "artist": "A", "ai_tool": "none", "target_platforms": ["spotify"], '
        '"monetize": false}'
    )

    assert old.distributor is Distributor.NONE
    assert TrackInput.model_validate_json(track(distributor="amuse").model_dump_json()
                                          ).distributor is Distributor.AMUSE


# ---- prompt --------------------------------------------------------------------------------

def test_only_the_youtube_music_cid_check_sees_the_distributor() -> None:
    t = track(distributor="amuse")

    assert '"distributor": "amuse"' in build_check_message("youtube_music_cid", t)
    for other in ("license", "youtube_channel", "spotify", "apple_music", "deezer", "soundcloud"):
        assert "distributor" not in build_check_message(other, t)


def test_the_other_track_facts_are_unchanged_for_every_check() -> None:
    t = track(distributor="other")

    for check in ("youtube_music_cid", "spotify"):
        message = build_check_message(check, t)
        assert '"title": "Song"' in message and '"monetize": true' in message


def test_the_prompt_takes_the_distributor_from_the_field_and_never_from_the_notes() -> None:
    assert 'field "distributor"' in CHECK_SYSTEM_PROMPT
    assert "Use only that field" in CHECK_SYSTEM_PROMPT
    assert "Never take a distributor from the notes" in CHECK_SYSTEM_PROMPT
    assert "Released via" not in CHECK_SYSTEM_PROMPT


def test_a_distributor_in_the_notes_is_still_just_data_for_the_message() -> None:
    message = build_check_message("youtube_music_cid", track(notes="Released via Amuse."))

    assert '"distributor": "none"' in message and "Released via Amuse." in message


# ---- eval cases ----------------------------------------------------------------------------

def test_fully_ai_youtube_cid_names_amuse_in_the_field_not_in_the_notes() -> None:
    c = case("fully_ai_youtube_cid")

    assert c.input.distributor is Distributor.AMUSE and c.input.notes == ""
    assert c.expected["youtube_music_cid"].verdict == "not_allowed"
    assert c.expected["youtube_music_cid"].expected_monetization == "not_allowed"


def test_no_other_case_sets_a_distributor() -> None:
    others = [p for p in CASES.glob("*.json") if p.stem != "fully_ai_youtube_cid"]

    assert others and all(case(p.stem).input.distributor is Distributor.NONE for p in others)


@pytest.mark.parametrize(("case_id", "check"),
                         [("fully_ai_deezer", "deezer"), ("udio_any_platform", "soundcloud")])
def test_checks_without_a_mandatory_user_duty_are_labeled_allowed(case_id, check) -> None:
    expected = case(case_id).expected[check]

    assert expected.verdict == "allowed"
    assert expected.key_action.startswith("No action needed")
