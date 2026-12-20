"""Stage D as the worker runs it, with a fake search: the switches, the index, the hints, the
bands, the schema and the worker's offer. No essentia, no model, no audio of value."""

import io
import json
from datetime import UTC, datetime

import pytest

sf = pytest.importorskip("soundfile")
pytest.importorskip("scipy")

import numpy as np  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from music_rights_agent.audio import (  # noqa: E402
    check_bands,
    constants,
    cover,
    melody,
    stage_cover,
)
from music_rights_agent.audio.worker import RESULT_TYPES, LocalWorker  # noqa: E402
from music_rights_agent.config import Settings  # noqa: E402
from music_rights_agent.schemas.audio_check import (  # noqa: E402
    AudioJob,
    CoverHint,
    CoverStage,
    ReferenceInfo,
)

INFO = {"title": "Drunk", "artist": "Chamomile", "license": "CC-BY 3.0", "url": "http://x.test/d"}


def wav(seconds: float = 12, rate: int = 16_000) -> bytes:
    buffer = io.BytesIO()
    sf.write(buffer, np.zeros(int(seconds * rate), np.float32), rate, format="WAV")
    return buffer.getvalue()


def settings(folder, **values) -> Settings:
    return Settings(_env_file=None, audio_noncommercial=True, audio_cover=True, data_dir=folder,
                    **values)


@pytest.fixture
def built(tmp_path):
    """An index of three references; the third has no description. Row i starts with i."""
    folder = tmp_path / "audio_cover"
    index, tune = cover.CoverIndex(), melody.MelodyIndex()
    for i, name in enumerate(("fma-1", "fma-2", "fma-3")):
        index.add(name, np.full((20, 12), i, np.float32))
        tune.add(name, np.full(30, i, np.int8))
    index.save(folder)
    tune.save(folder)
    (folder / "references.json").write_text(
        json.dumps({"fma-1": INFO, "fma-2": {**INFO, "title": "Two"}}), encoding="utf-8")
    stage_cover._load.cache_clear()
    return tmp_path


@pytest.fixture
def fakes(monkeypatch):
    """The chroma is one frame; a pair scores by the value of the reference (2 beats 1 beats 0)."""
    monkeypatch.setattr(cover, "chroma", lambda wave, rate, seconds=None: np.ones((20, 12)))
    monkeypatch.setattr(cover, "similarity", lambda q, r: 10.0 + 3 * float(r[0, 0]))
    monkeypatch.setattr(melody, "notes", lambda wave, rate: [(0.0, 0.5, 60), (0.6, 1.0, 62)])
    monkeypatch.setattr(melody, "align", lambda q, r: float(r[0]) / 2)


def test_without_the_switches_the_stage_says_why(tmp_path) -> None:
    no_flag = Settings(_env_file=None, audio_cover=True, data_dir=tmp_path)
    no_switch = Settings(_env_file=None, audio_noncommercial=True, data_dir=tmp_path)
    for given in (no_flag, no_switch):
        result = stage_cover.cover_stage(wav(), given)
        assert result.status == "unavailable" and "AUDIO_COVER" in result.reason


def test_without_an_index_the_stage_says_how_to_build_it(tmp_path) -> None:
    result = stage_cover.cover_stage(wav(), settings(tmp_path))
    assert result.status == "unavailable" and "cover_index.py build" in result.reason
    assert result.hints == []


def test_the_best_references_come_first_with_their_description(built, fakes) -> None:
    result = stage_cover.cover_stage(wav(), settings(built))

    assert result.status == "done" and result.model_revision.startswith("essentia")
    assert [h.reference.id for h in result.hints] == ["fma-2", "fma-1"]  # fma-3 has no license
    assert result.hints[0].reference.title == "Two" and result.hints[0].melody is None
    assert result.hints[0].harmony > result.hints[1].harmony and not result.melody_used
    assert result.reference_set == "3 tracks" and result.query_seconds == 12.0


def test_the_query_is_cut_to_the_searched_length(built, fakes, monkeypatch) -> None:
    seen = []
    monkeypatch.setattr(cover, "chroma", lambda wave, rate, seconds=None: seen.append(len(wave))
                        or np.ones((20, 12)))
    result = stage_cover.cover_stage(wav(constants.COVER_MAX_SECONDS + 40), settings(built))
    assert seen == [constants.COVER_MAX_SECONDS * 16_000]
    assert result.query_seconds == constants.COVER_MAX_SECONDS


def test_the_melody_is_added_only_where_it_is_switched_on(built, fakes) -> None:
    result = stage_cover.cover_stage(wav(), settings(built, audio_cover_melody=True))

    assert result.melody_used and result.hints[0].melody is not None
    assert result.hints[0].score == pytest.approx(result.hints[0].harmony + result.hints[0].melody,
                                                  abs=0.02)


def test_a_missing_package_or_a_damaged_index_make_the_stage_unavailable(
    built, fakes, monkeypatch
) -> None:
    def missing(wave, rate, seconds=None):
        raise ModuleNotFoundError("essentia")

    monkeypatch.setattr(cover, "chroma", missing)
    result = stage_cover.cover_stage(wav(), settings(built))
    assert result.status == "unavailable" and "not installed" in result.reason

    (built / "audio_cover/cover.json").write_text('{"names": ["x"]}', encoding="utf-8")
    stage_cover._load.cache_clear()
    result = stage_cover.cover_stage(wav(), settings(built))
    assert result.status == "unavailable" and "ValueError" in result.reason


def hint(score: float) -> CoverHint:
    reference = ReferenceInfo(id="fma-1", **INFO)
    return CoverHint(reference=reference, score=score, harmony=score)


def test_the_band_follows_the_measured_limit(monkeypatch) -> None:
    monkeypatch.setitem(constants.COVER_LIMITS, "D", 4.0)
    monkeypatch.setitem(constants.COVER_LIMITS, "D+E", 8.0)
    margin = constants.COVER_HIGH_MARGIN

    assert check_bands.cover_band(4.0, False) == "low"  # at the limit is what chance reaches
    assert check_bands.cover_band(4.1, False) == "medium"
    assert check_bands.cover_band(4.0 + margin + 0.1, False) == "high"
    assert check_bands.cover_band(5.0, True) == "low"  # the melody's sum has its own limit


def test_bands_are_computed_on_read_not_trusted_from_the_worker(monkeypatch) -> None:
    monkeypatch.setitem(constants.COVER_LIMITS, "D", 4.0)
    stage = CoverStage(status="done", hints=[hint(5.0)])
    forged = stage.model_copy(update={"hints": [hint(5.0).model_copy(update={"band": "high"})]})
    job = AudioJob(job_id="j", run_id="r", status="done", created_at=datetime.now(UTC),
                   expected_stages=["D"], stages=[forged])

    shown = check_bands.banded_job(job, Settings(_env_file=None))

    assert shown.stages[0].hints[0].band == "medium"


def test_a_stage_that_is_not_done_has_a_reason_and_no_hints() -> None:
    with pytest.raises(ValidationError):
        CoverStage(status="unavailable")
    with pytest.raises(ValidationError):
        CoverStage(status="failed", reason="x", hints=[hint(5.0)])
    assert CoverStage(status="done").hints == []  # it ran and found nothing


def test_stage_d_needs_the_flag_and_its_own_switch() -> None:
    functions = {s: (lambda data, given: None) for s in ("B", "D", "G")}
    both = Settings(_env_file=None, audio_noncommercial=True, audio_cover=True)

    assert LocalWorker(Settings(_env_file=None), functions).stages == ["B", "G"]
    assert LocalWorker(Settings(_env_file=None, audio_noncommercial=True),
                       functions).stages == ["B", "G"]
    assert LocalWorker(Settings(_env_file=None, audio_cover=True), functions).stages == ["B", "G"]
    assert LocalWorker(both, functions).stages == ["B", "G", "D"]
    assert RESULT_TYPES["D"] is CoverStage
