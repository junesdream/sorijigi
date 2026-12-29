"""Score bands (high / medium / low) of the audio hint. Pure: runs without the audio extra."""

import json

import pytest
from pydantic import ValidationError

from music_rights_agent.audio.bands import band_of, banded, parse_stored, with_bands
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio import AudioSimilarity, SimilarityHit

SETTINGS = Settings(_env_file=None, audio_band_high=0.90, audio_band_low=0.50)


def hit_dict(score: float, **extra) -> dict:
    return {"title": "Song", "artist": "Artist", "license": "CC-BY 4.0",
            "url": "http://freemusicarchive.org/x", "score": score, **extra}


def stored(*scores: float, **extra) -> str:
    """A result as it was stored before bands existed: no band, no top_band."""
    return json.dumps({"hits": [hit_dict(s, **extra) for s in scores], "model": "m",
                       "reference_count": 28})


def test_the_defaults_are_the_measured_limits() -> None:
    assert Settings.model_fields["audio_band_high"].default == 0.90
    assert Settings.model_fields["audio_band_low"].default == 0.50


@pytest.mark.parametrize(
    ("score", "band"),
    [(0.4999, "low"), (0.50, "medium"), (0.8999, "medium"), (0.90, "high"),
     (1.0, "high"), (0.0, "low"), (-0.2, "low")],
)
def test_band_boundaries(score, band) -> None:
    assert band_of(score, SETTINGS) == band


def test_the_limits_come_from_the_settings() -> None:
    strict = Settings(_env_file=None, audio_band_high=0.95, audio_band_low=0.70)

    assert band_of(0.90, strict) == "medium" and band_of(0.6999, strict) == "low"
    assert band_of(0.95, strict) == "high"


def test_low_above_high_is_refused_and_equal_limits_leave_no_medium_band() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, audio_band_high=0.5, audio_band_low=0.6)

    same = Settings(_env_file=None, audio_band_high=0.7, audio_band_low=0.7)
    assert (band_of(0.7, same), band_of(0.6999, same)) == ("high", "low")


def test_an_old_stored_result_without_bands_gets_them_when_read() -> None:
    audio = parse_stored(stored(0.93, 0.62, 0.31), SETTINGS)

    assert [h.band for h in audio.hits] == ["high", "medium", "low"]
    assert audio.top_band == "high"
    assert json.loads(audio.model_dump_json())["top_band"] == "high"


def test_bands_are_recomputed_from_the_current_limits_not_taken_from_storage() -> None:
    old = stored(0.80, band="high")  # stored when the limit was lower
    later = parse_stored(old, SETTINGS)

    assert later.hits[0].band == "medium" and later.top_band == "medium"


def test_a_stored_result_without_hits_has_no_top_band() -> None:
    audio = parse_stored('{"hits": [], "model": "m", "reference_count": 28}', SETTINGS)

    assert audio.hits == [] and audio.top_band is None


def test_the_band_follows_the_score_as_shown_with_two_decimals() -> None:
    # 0.8999 is shown as 0.90, so it must not read "medium" next to a displayed 0.90.
    audio = parse_stored(stored(0.8999), SETTINGS)

    assert audio.hits[0].score == 0.90 and audio.hits[0].band == "high"
    assert banded({"hits": [hit_dict(0.4949)]}, SETTINGS)["hits"][0]["band"] == "low"  # 0.49


def test_with_bands_applies_other_limits_to_a_finished_result() -> None:
    audio = parse_stored(stored(0.80), SETTINGS)
    other = Settings(_env_file=None, audio_band_high=0.75, audio_band_low=0.5)

    again = with_bands(audio, other)

    assert audio.top_band == "medium" and again.top_band == "high"
    assert again.hits[0].band == "high" and again.model == audio.model


def test_a_hit_needs_a_band_and_top_band_must_match_the_best_hit() -> None:
    with pytest.raises(ValidationError):
        SimilarityHit(**hit_dict(0.5))  # no band

    hit = SimilarityHit(**hit_dict(0.5), band="medium")
    with pytest.raises(ValidationError, match="top_band"):
        AudioSimilarity(hits=[hit], model="m", reference_count=1, top_band="high")
    with pytest.raises(ValidationError, match="top_band"):
        AudioSimilarity(hits=[], model="m", reference_count=1, top_band="low")
    ok = AudioSimilarity(hits=[hit], model="m", reference_count=1, top_band="medium")
    assert ok.top_band == "medium"


def test_stage_g_set_has_no_bands_while_it_misses_its_bar() -> None:
    from music_rights_agent.audio import constants

    assert constants.STYLE_BAND_LIMITS is None  # dev AUC 0.79 < 0.90 (audio_style.md)
    assert band_of(0.99, SETTINGS, "audio_style") is None
    result = banded({**json.loads(stored(0.99, 0.4)), "collection": "audio_style"}, SETTINGS)
    assert [h["band"] for h in result["hits"]] == [None, None] and result["top_band"] is None
    assert AudioSimilarity.model_validate(result).top_band is None
    assert banded(json.loads(stored(0.99)), SETTINGS)["top_band"] == "high"  # full mode keeps them


def test_stage_g_set_gets_bands_once_limits_are_measured(monkeypatch) -> None:
    from music_rights_agent.audio import constants

    monkeypatch.setattr(constants, "STYLE_BAND_LIMITS", (0.95, 0.80))
    assert [band_of(s, SETTINGS, "audio_style") for s in (0.95, 0.94, 0.79)] == [
        "high", "medium", "low"]
