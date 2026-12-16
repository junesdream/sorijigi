"""The three stages as the worker runs them: landmark (a small real index of synthetic songs),
AcoustID (fake fingerprinter and lookup) and the missing-piece cases. No model, no network."""

import io
import json
import os
from pathlib import Path

import pytest

sf = pytest.importorskip("soundfile")
pytest.importorskip("scipy")

from song_helpers import RATE, song  # noqa: E402

from music_rights_agent.audio import stage_acoustid, stage_landmark  # noqa: E402
from music_rights_agent.audio.acoustid_lookup import AcoustidLookup  # noqa: E402
from music_rights_agent.audio.landmark import LandmarkIndex  # noqa: E402
from music_rights_agent.config import Settings  # noqa: E402

INFO = {"title": "Song A", "artist": "Band", "license": "CC-BY 4.0", "url": "http://x.test/a"}


def wav(wave) -> bytes:
    buffer = io.BytesIO()
    sf.write(buffer, wave, RATE, format="WAV")
    return buffer.getvalue()


@pytest.fixture
def settings(tmp_path) -> Settings:
    stage_landmark._load.cache_clear()
    return Settings(_env_file=None, data_dir=tmp_path)


@pytest.fixture
def built(settings):
    """An index of two synthetic songs in the folder the worker reads, with descriptions."""
    index = LandmarkIndex(hashbits=16)
    index.add("a", song(1), RATE)
    index.add("b", song(2), RATE)
    folder = settings.audio_landmark_dir
    index.save(folder)
    (folder / "references.json").write_text(json.dumps({"a": INFO}), encoding="utf-8")  # no "b"
    return folder


# ---- B -------------------------------------------------------------------------------------------

def test_an_excerpt_is_found_with_its_reference_and_time_ranges(settings, built) -> None:
    excerpt = song(1)[10 * RATE: 30 * RATE]

    stage = stage_landmark.landmark_stage(wav(excerpt), settings)

    assert stage.status == "done" and stage.reference_set == "2 tracks"
    assert stage.query_seconds == pytest.approx(20.0, abs=0.01)
    assert stage.model_revision.startswith("audfprint ") and "density" in stage.model_revision
    top = stage.hints[0]
    assert top.reference.title == "Song A" and top.reference.license == "CC-BY 4.0"
    assert top.offset_s == pytest.approx(10.0, abs=0.1)
    assert 9 < top.reference_start_s < 13 and 27 < top.reference_end_s < 31
    assert top.band is None and top.score > 100  # bands are the backend's job


def test_a_hit_on_a_track_without_a_description_is_not_shown(settings, built) -> None:
    stage = stage_landmark.landmark_stage(wav(song(2)[:20 * RATE]), settings)  # "b" has none

    assert stage.status == "done"
    assert all(h.reference.id == "a" and h.score < 30 for h in stage.hints)  # chance only


def test_an_unrelated_track_gets_only_chance_scores(settings, built) -> None:
    # synthetic songs share a small vocabulary of notes, so a few hashes line up by chance
    # (the real collection's limits are in the evaluation): the matches themselves are in the 1000s
    stage = stage_landmark.landmark_stage(wav(song(9)[:20 * RATE]), settings)

    assert stage.status == "done" and all(h.score < 30 for h in stage.hints)


def test_without_an_index_the_stage_says_how_to_build_it(settings) -> None:
    stage = stage_landmark.landmark_stage(wav(song(1)[:12 * RATE]), settings)

    assert stage.status == "unavailable" and "landmark_index.py build" in stage.reason


def test_an_index_without_its_descriptions_is_unavailable(settings, built) -> None:
    (built / "references.json").unlink()

    stage = stage_landmark.landmark_stage(wav(song(1)[:12 * RATE]), settings)

    assert stage.status == "unavailable"


def test_an_index_of_another_version_is_unavailable_not_a_crash(settings, built) -> None:
    meta = json.loads((built / "index.json").read_text())
    (built / "index.json").write_text(json.dumps({**meta, "audfprint_commit": "other"}))

    stage = stage_landmark.landmark_stage(wav(song(1)[:12 * RATE]), settings)

    assert stage.status == "unavailable" and "ValueError" in stage.reason


# ---- A -------------------------------------------------------------------------------------------

KEY = "appkey12345"
ANSWER = {"status": "ok", "results": [{"id": "x", "score": 0.97, "recordings": [
    {"id": "abc", "title": "Drunk", "artists": [{"name": "Chamomile"}]}]}]}


def lookup_with(monkeypatch, answer, seen: dict | None = None) -> None:
    def fingerprinter(path: str, seconds: int):
        if seen is not None:
            seen["bytes"] = Path(path).read_bytes()
            seen["path"] = path
        return 200.0, "AQAA"

    stage = AcoustidLookup(KEY, fingerprinter=fingerprinter, lookup=lambda *a, **k: answer)
    monkeypatch.setattr(stage_acoustid, "from_settings", lambda settings: stage)


def test_stage_a_is_unavailable_while_the_service_is_switched_off() -> None:
    result = stage_acoustid.acoustid_stage(b"audio", Settings(_env_file=None))

    assert result.status == "unavailable" and "non-commercial" in result.reason


def test_a_known_recording_becomes_a_hint_with_its_musicbrainz_link(monkeypatch) -> None:
    lookup_with(monkeypatch, ANSWER)

    result = stage_acoustid.acoustid_stage(b"audio", Settings(_env_file=None))

    assert result.status == "done" and result.reference_set == "AcoustID database"
    hint = result.recordings[0]
    assert (hint.title, hint.artist, hint.score) == ("Drunk", "Chamomile", 0.97)
    assert hint.url == "https://musicbrainz.org/recording/abc" and hint.band is None


def test_an_unknown_track_is_done_with_no_hints(monkeypatch) -> None:
    lookup_with(monkeypatch, {"status": "ok", "results": []})

    result = stage_acoustid.acoustid_stage(b"audio", Settings(_env_file=None))

    assert result.status == "done" and result.recordings == []


def test_a_failed_lookup_is_unavailable_with_its_reason(monkeypatch) -> None:
    lookup_with(monkeypatch, {"status": "error"})

    result = stage_acoustid.acoustid_stage(b"audio", Settings(_env_file=None))

    assert result.status == "unavailable" and "lookup failed" in result.reason


def test_the_upload_reaches_fpcalc_as_a_file_that_is_gone_afterwards(monkeypatch) -> None:
    seen: dict = {}
    lookup_with(monkeypatch, ANSWER, seen)

    stage_acoustid.acoustid_stage(b"the-upload-bytes", Settings(_env_file=None))

    assert seen["bytes"] == b"the-upload-bytes"
    assert not os.path.exists(seen["path"])  # nothing of the audio is kept
