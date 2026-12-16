"""Stage A: AcoustID lookup. A fake fingerprinter and a fake lookup stand in for `fpcalc` and the
web service: no binary, no network, no key. The numbers of the real evaluation are in
docs/evaluation/audio_acoustid.md."""

import numpy as np
import pytest
from pydantic import ValidationError

from music_rights_agent.audio.acoustid_lookup import AcoustidLookup, from_settings
from music_rights_agent.audio.constants import ACOUSTID_MAX_SECONDS, ACOUSTID_URL
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio import AcoustidResult, ReleasedRecording

KEY = "secretkey1"


def recording(rec_id: str, title: str = "Song", artists: list[dict] | None = None) -> dict:
    return {"id": rec_id, "title": title, "artists": artists or [{"name": "Band"}]}


def answer(*results: tuple[float, list[dict]]) -> dict:
    return {"status": "ok",
            "results": [{"id": f"r{i}", "score": s, "recordings": r}
                        for i, (s, r) in enumerate(results)]}


def fake_fingerprint(path: str, seconds: int) -> tuple[float, str]:
    return 201.5, "AQAA"


def make(reply: dict, **kwargs) -> tuple[AcoustidLookup, list[dict]]:
    calls: list[dict] = []

    def lookup(apikey, fp, duration, meta=None, timeout=None):
        calls.append({"key": apikey, "fp": fp, "duration": duration, "meta": meta,
                      "timeout": timeout})
        return reply

    return AcoustidLookup(KEY, fingerprinter=fake_fingerprint, lookup=lookup, **kwargs), calls


def test_a_known_recording_is_a_match_with_title_artist_and_link():
    stage, calls = make(answer((0.97, [recording("abc", "Drunk", [
        {"name": "Chamomile", "joinphrase": " feat. "}, {"name": "Guest"}])])))
    result = stage.identify("song.mp3")
    assert result.status == "match"
    assert result.duration_s == 201.5
    top = result.recordings[0]
    assert (top.recording_id, top.title, top.artist) == ("abc", "Drunk", "Chamomile feat. Guest")
    assert top.url == "https://musicbrainz.org/recording/abc"
    assert calls == [{"key": KEY, "fp": "AQAA", "duration": 201.5, "meta": ["recordings"],
                      "timeout": stage.timeout_s}]


def test_only_scores_from_min_score_count_and_the_best_comes_first():
    reply = answer((0.60, [recording("weak")]), (0.99, [recording("strong")]),
                   (0.85, [recording("middle")]))
    stage, _ = make(reply, min_score=0.8)
    result = stage.identify("x.mp3")
    assert [r.recording_id for r in result.recordings] == ["strong", "middle"]


def test_a_recording_in_two_results_is_listed_once_with_its_best_score():
    reply = answer((0.85, [recording("same")]), (0.95, [recording("same"), recording("other")]))
    stage, _ = make(reply)
    found = {r.recording_id: r.score for r in stage.identify("x.mp3").recordings}
    assert found == {"same": 0.95, "other": 0.95}


def test_no_result_or_only_weak_results_is_no_match_not_an_error():
    for reply in ({"status": "ok", "results": []}, answer((0.3, [recording("a")])),
                  answer((0.99, []))):  # a result without a recording is not a match
        result = make(reply)[0].identify("x.mp3")
        assert (result.status, result.recordings, result.reason) == ("no_match", [], "")


def test_a_failed_fingerprint_is_unavailable_and_nothing_is_sent():
    sent = []

    def broken(path, seconds):
        raise OSError("fpcalc not found")

    stage = AcoustidLookup(KEY, fingerprinter=broken, lookup=lambda *a, **k: sent.append(a))
    result = stage.identify("x.mp3")
    assert result.status == "unavailable"
    assert "fpcalc not found" in result.reason
    assert sent == []


def test_a_failed_lookup_is_unavailable_and_the_reason_hides_the_key():
    def failing(apikey, fp, duration, meta=None, timeout=None):
        raise OSError(f"HTTP request failed: 503 for client={apikey}")

    stage = AcoustidLookup(KEY, fingerprinter=fake_fingerprint, lookup=failing)
    result = stage.identify("x.mp3")
    assert result.status == "unavailable"
    assert KEY not in result.reason
    assert "503" in result.reason
    assert result.duration_s == 201.5


def test_a_service_error_status_is_unavailable_not_no_match():
    result = make({"status": "error", "error": {"code": 3, "message": "invalid API key"}})[
        0].identify("x.mp3")
    assert result.status == "unavailable"
    assert "error" in result.reason


def test_a_malformed_answer_is_unavailable():
    result = make({"status": "ok", "results": [{"recordings": []}]})[0].identify("x.mp3")
    assert result.status == "unavailable"


def test_the_first_120_seconds_are_fingerprinted():
    seen = []

    def spy(path, seconds):
        seen.append(seconds)
        return 10.0, "AQAA"

    AcoustidLookup(KEY, fingerprinter=spy, lookup=lambda *a, **k: answer()).identify("x.mp3")
    assert seen == [ACOUSTID_MAX_SECONDS] == [120]


def test_a_key_is_required():
    with pytest.raises(ValueError, match="key"):
        AcoustidLookup("")


def test_identify_wave_hands_fpcalc_a_wav_file_that_holds_the_audio():
    sf = pytest.importorskip("soundfile")
    seen = {}

    def spy(path, seconds):
        data, rate = sf.read(path)
        seen.update(suffix=path[-4:], rate=rate, samples=len(data))
        return 3.0, "AQAA"

    stage = AcoustidLookup(KEY, fingerprinter=spy, lookup=lambda *a, **k: answer())
    stage.identify_wave(np.zeros(32_000, dtype=np.float32), 16_000)
    assert seen == {"suffix": ".wav", "rate": 16_000, "samples": 32_000}


def test_the_stage_is_off_without_the_flag_or_without_the_key():
    both = {"audio_noncommercial": True, "acoustid_api_key": KEY}
    assert from_settings(Settings(_env_file=None)) is None
    assert from_settings(Settings(_env_file=None, acoustid_api_key=KEY)) is None
    assert from_settings(Settings(_env_file=None, audio_noncommercial=True)) is None
    on = from_settings(Settings(_env_file=None, **both))
    assert isinstance(on, AcoustidLookup)
    assert on.api_key == KEY


def test_pyacoustid_is_pointed_at_https():
    acoustid = pytest.importorskip("acoustid")
    AcoustidLookup(KEY)._tools()
    assert acoustid.API_BASE_URL == ACOUSTID_URL
    assert ACOUSTID_URL.startswith("https://")


def test_result_schema_rules():
    rec = ReleasedRecording(recording_id="a", score=0.9)
    with pytest.raises(ValidationError):  # a match without a recording
        AcoustidResult(status="match")
    with pytest.raises(ValidationError):  # recordings without a match
        AcoustidResult(status="no_match", recordings=[rec])
    with pytest.raises(ValidationError):  # unavailable says why
        AcoustidResult(status="unavailable")
    with pytest.raises(ValidationError):  # best first
        AcoustidResult(status="match", recordings=[
            rec, ReleasedRecording(recording_id="b", score=0.95)])
    with pytest.raises(ValidationError):
        ReleasedRecording(recording_id="a", score=1.2)
