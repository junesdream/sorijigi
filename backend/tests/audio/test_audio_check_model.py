"""The audio check job: schemas, bands and the local worker. No audio, no model, no network."""

import time
from datetime import UTC, datetime

import pytest
from pydantic import TypeAdapter, ValidationError

from music_rights_agent.audio.check_bands import (
    acoustid_band,
    banded_job,
    landmark_band,
    landmark_limit,
)
from music_rights_agent.audio.worker import LocalWorker
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio import AUDIO_NOTE, AudioSimilarity, SimilarityHit
from music_rights_agent.schemas.audio_check import (
    AcoustidStage,
    AudioJob,
    LandmarkHint,
    LandmarkStage,
    ReferenceInfo,
    ReleasedHint,
    StageResult,
    StyleStage,
)

REFERENCE = ReferenceInfo(
    id="fma-1", title="Drunk", artist="Chamomile", license="CC-BY 3.0", url="http://x.test/drunk"
)


def hint(score: int = 30, **kwargs) -> LandmarkHint:
    values = {"reference": REFERENCE, "score": score, "query_start_s": 10.0, "query_end_s": 40.0,
              "reference_start_s": 5.0, "reference_end_s": 35.0, "offset_s": -5.0, **kwargs}
    return LandmarkHint(**values)


def similarity(score: float = 0.95) -> AudioSimilarity:
    top = SimilarityHit(title="T", artist="A", license="CC0 1.0", url="http://x.test", score=score,
                        band="low")  # a worker's band: the backend replaces it
    return AudioSimilarity(hits=[top], model="m", reference_count=30, top_band="low",
                           note=AUDIO_NOTE)


def job(stages: list[StageResult], expected="ABG", **kwargs) -> AudioJob:
    values = {"job_id": "j1", "run_id": "r1", "status": "done", "created_at": datetime.now(UTC),
              "expected_stages": list(expected), "stages": stages, **kwargs}
    return AudioJob(**values)


# ---- schemas -------------------------------------------------------------------------------------

def test_a_stage_that_is_not_done_has_a_reason_and_no_hints() -> None:
    with pytest.raises(ValidationError):
        LandmarkStage(status="unavailable")  # no reason
    with pytest.raises(ValidationError):
        LandmarkStage(status="failed", reason="broke", hints=[hint()])
    with pytest.raises(ValidationError):
        AcoustidStage(status="unavailable", reason="off", recordings=[
            ReleasedHint(recording_id="r", score=0.9, url="http://x.test")])
    assert LandmarkStage(status="done").hints == []  # done with nothing found is valid


def test_a_finished_style_stage_has_its_similarity() -> None:
    with pytest.raises(ValidationError):
        StyleStage(status="done")
    assert StyleStage(status="done", similarity=similarity()).similarity is not None


def test_a_time_range_must_not_end_before_it_starts() -> None:
    with pytest.raises(ValidationError):
        hint(query_start_s=20.0, query_end_s=10.0)


def test_unknown_fields_are_refused() -> None:
    with pytest.raises(ValidationError):
        LandmarkStage(status="done", verdict="copy")


def test_the_job_rules() -> None:
    done = LandmarkStage(status="done")
    with pytest.raises(ValidationError):  # a stage twice
        job([done, done])
    with pytest.raises(ValidationError):  # a stage the server does not run
        job([done], expected="A")
    with pytest.raises(ValidationError):  # a failed job says why
        job([], status="failed")
    assert job([], status="failed", error="stopped").error == "stopped"


def test_stage_results_round_trip_by_their_stage_id() -> None:
    adapter = TypeAdapter(list[StageResult])
    stages = [AcoustidStage(status="done"), LandmarkStage(status="done", hints=[hint()]),
              StyleStage(status="done", similarity=similarity())]
    again = adapter.validate_json(adapter.dump_json(stages))
    assert [type(s) for s in again] == [AcoustidStage, LandmarkStage, StyleStage]
    assert again[1].hints[0].reference.title == "Drunk"


# ---- bands ---------------------------------------------------------------------------------------

def test_the_landmark_limit_follows_the_length_of_the_query() -> None:
    assert [landmark_limit(s) for s in (10, 19.9, 20, 59, 60, 600)] == [8, 8, 10, 10, 23, 23]


def test_landmark_bands_are_low_below_the_limit_and_high_at_twice_it() -> None:
    assert [landmark_band(s, 200) for s in (5, 22, 23, 45, 46, 400)] == [
        "low", "low", "medium", "medium", "high", "high"]
    assert [landmark_band(s, 10) for s in (7, 8, 15, 16)] == ["low", "medium", "medium", "high"]


def test_acoustid_bands() -> None:
    assert [acoustid_band(s) for s in (0.5, 0.79, 0.8, 0.89, 0.9, 1.0)] == [
        "low", "low", "medium", "medium", "high", "high"]


def test_banding_a_job_fills_every_stage_and_never_trusts_the_worker() -> None:
    stages = [
        AcoustidStage(status="done", recordings=[
            ReleasedHint(recording_id="r", score=0.95, url="http://x.test", band="low")]),
        LandmarkStage(status="done", hints=[hint(30), hint(60), hint(3)], query_seconds=200),
        StyleStage(status="done", similarity=similarity(0.95)),
    ]
    banded = banded_job(job(stages), Settings(_env_file=None))
    assert banded.stages[0].recordings[0].band == "high"  # the worker said "low"
    assert [h.band for h in banded.stages[1].hints] == ["medium", "high", "low"]
    assert banded.stages[2].similarity.hits[0].band == "high"  # AUDIO_BAND_HIGH is 0.90
    stored = job(stages).stages[1].hints[0].band
    assert stored is None  # the model itself holds no band until it is read


def test_banding_leaves_stages_without_hints_alone() -> None:
    stages = [LandmarkStage(status="unavailable", reason="no index"),
              StyleStage(status="unavailable", reason="no model")]
    assert banded_job(job(stages), Settings(_env_file=None)).stages == stages


# ---- the local worker ----------------------------------------------------------------------------

def make_functions(calls: list[str], **overrides):
    def fn(stage, result):
        def run(data: bytes, settings: Settings):
            calls.append(stage)
            return result(data) if callable(result) else result
        return run

    return {"A": fn("A", AcoustidStage(status="done")),
            "B": fn("B", LandmarkStage(status="done")),
            "G": fn("G", StyleStage(status="done", similarity=similarity())), **overrides}


async def collect(worker: LocalWorker) -> list:
    return [result async for result in worker.check(b"audio")]


def settings(**values) -> Settings:
    return Settings(_env_file=None, **values)


def test_stage_a_is_offered_only_with_the_flag_and_a_key() -> None:
    functions = make_functions([])
    assert LocalWorker(settings(), functions).stages == ["B", "G"]
    assert LocalWorker(settings(audio_noncommercial=True), functions).stages == ["B", "G"]
    assert LocalWorker(settings(acoustid_api_key="k"), functions).stages == ["B", "G"]
    both = settings(audio_noncommercial=True, acoustid_api_key="k")
    assert LocalWorker(both, functions).stages == ["A", "B", "G"]


async def test_the_stages_run_in_order_and_each_result_arrives_when_it_is_ready() -> None:
    calls: list[str] = []
    both = settings(audio_noncommercial=True, acoustid_api_key="k")
    worker = LocalWorker(both, make_functions(calls))
    seen = []
    async for result in worker.check(b"audio"):
        seen.append((result.stage, list(calls)))  # what had run when this result came
    assert seen == [("A", ["A"]), ("B", ["A", "B"]), ("G", ["A", "B", "G"])]


async def test_a_stage_that_raises_is_failed_without_its_message_and_the_rest_still_run() -> None:
    def broken(data: bytes, settings: Settings):
        raise RuntimeError("secret key abc123 leaked in a message")

    worker = LocalWorker(settings(), make_functions([], B=broken))
    results = await collect(worker)
    assert [r.stage for r in results] == ["B", "G"]
    failed = next(r for r in results if r.stage == "B")
    assert failed.status == "failed" and failed.reason == "The stage failed (RuntimeError)."
    assert "abc123" not in failed.reason
    assert next(r for r in results if r.stage == "G").status == "done"


async def test_a_stage_that_takes_too_long_is_failed() -> None:
    def slow(data: bytes, settings: Settings):
        time.sleep(0.5)
        return LandmarkStage(status="done")

    worker = LocalWorker(settings(), make_functions([], B=slow), timeout_s=0.05)
    results = await collect(worker)
    failed = next(r for r in results if r.stage == "B")
    assert failed.status == "failed" and "too long" in failed.reason


async def test_the_worker_hands_each_stage_the_same_bytes_and_settings() -> None:
    got = []

    def spy(data: bytes, given: Settings):
        got.append((data, given))
        return LandmarkStage(status="done")

    own = settings()
    await collect(LocalWorker(own, make_functions([], B=spy)))
    assert got == [(b"audio", own)]
