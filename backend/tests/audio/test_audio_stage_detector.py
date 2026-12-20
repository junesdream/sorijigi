"""Stage F as the worker runs it, with a fake detector: the flag, the window, the error rates,
owner-only, and the cases where it cannot run. No model, no weights."""

import io

import pytest

sf = pytest.importorskip("soundfile")
pytest.importorskip("scipy")

import numpy as np  # noqa: E402

from music_rights_agent.audio import constants, detector, stage_detector  # noqa: E402
from music_rights_agent.config import Settings  # noqa: E402
from music_rights_agent.schemas.audio_check import DetectorStage  # noqa: E402

ON = Settings(_env_file=None, audio_noncommercial=True, audio_detector=True)


def wav(seconds: float = 12, rate: int = 16_000) -> bytes:
    buffer = io.BytesIO()
    sf.write(buffer, np.zeros(int(seconds * rate), np.float32), rate, format="WAV")
    return buffer.getvalue()


class FakeDetector:
    revision = "sonics-spectttra-alpha-120s@094b32a"

    def __init__(self, score: float) -> None:
        self.score, self.seen = score, []

    def assess(self, wave, rate):
        self.seen.append((len(wave), rate))
        return detector.Scored(self.score, 0.0, len(wave) / rate, len(wave) / rate)


def fake(monkeypatch, score: float) -> FakeDetector:
    found = FakeDetector(score)
    monkeypatch.setattr(detector, "load_detector", lambda variant, device="auto": found)
    return found


def test_without_the_non_commercial_flag_the_stage_says_why(monkeypatch) -> None:
    found = fake(monkeypatch, 0.99)

    result = stage_detector.detector_stage(wav(), Settings(_env_file=None))

    assert result.status == "unavailable" and "non-commercial" in result.reason
    assert found.seen == [] and result.score is None  # nothing was loaded or scored


def test_the_detector_has_its_own_switch_on_top_of_the_non_commercial_flag(monkeypatch) -> None:
    found = fake(monkeypatch, 0.99)
    flag_only = Settings(_env_file=None, audio_noncommercial=True)
    own_switch_only = Settings(_env_file=None, audio_detector=True)

    for given in (flag_only, own_switch_only):
        result = stage_detector.detector_stage(wav(), given)
        assert result.status == "unavailable" and "AUDIO_DETECTOR" in result.reason
    assert found.seen == []


def test_a_score_at_or_above_the_threshold_is_flagged_with_the_measured_rates(monkeypatch) -> None:
    found = fake(monkeypatch, constants.DETECTOR_THRESHOLD)

    result = stage_detector.detector_stage(wav(12), ON)

    assert isinstance(result, DetectorStage) and result.status == "done"
    assert result.flagged is True and result.score == constants.DETECTOR_THRESHOLD
    assert result.threshold == constants.DETECTOR_THRESHOLD
    assert (result.window_start_s, result.window_end_s, result.track_seconds) == (0.0, 12.0, 12.0)
    assert result.model_revision == FakeDetector.revision
    assert result.rates.human_tracks == constants.DETECTOR_RATES["human_tracks"]
    assert found.seen == [(12 * 16_000, 16_000)]  # the decoded upload, at its own rate


def test_a_score_below_the_threshold_is_not_flagged(monkeypatch) -> None:
    fake(monkeypatch, constants.DETECTOR_THRESHOLD - 0.01)

    assert stage_detector.detector_stage(wav(), ON).flagged is False


def test_the_result_is_marked_owner_only(monkeypatch) -> None:
    fake(monkeypatch, 0.1)

    assert stage_detector.detector_stage(wav(), ON).owner_only is True


def test_a_missing_package_is_unavailable_with_the_install_command(monkeypatch) -> None:
    def missing(variant, device="auto"):
        raise ModuleNotFoundError("soxr")

    monkeypatch.setattr(detector, "load_detector", missing)

    result = stage_detector.detector_stage(wav(), ON)

    assert result.status == "unavailable" and "--extra audio-detector" in result.reason


def test_weights_that_cannot_be_downloaded_are_unavailable_not_failed(monkeypatch) -> None:
    def offline(variant, device="auto"):
        raise ConnectionError("no network")

    monkeypatch.setattr(detector, "load_detector", offline)

    result = stage_detector.detector_stage(wav(), ON)

    assert result.status == "unavailable" and "weights" in result.reason


def test_weights_that_fail_their_hash_are_not_hidden(monkeypatch) -> None:
    def tampered(variant, device="auto"):
        raise ValueError("pytorch_model.bin does not match its SHA-256")

    monkeypatch.setattr(detector, "load_detector", tampered)

    with pytest.raises(ValueError, match="SHA-256"):  # the worker turns it into a failed stage
        stage_detector.detector_stage(wav(), ON)


def test_the_measured_rates_in_the_constants_are_a_valid_record() -> None:
    from music_rights_agent.schemas.audio_check import DetectorRates

    rates = DetectorRates(**constants.DETECTOR_RATES)

    assert rates.human_flagged <= rates.human_tracks and rates.ai_detected <= rates.ai_tracks
    assert 0 <= constants.DETECTOR_THRESHOLD <= 1
    assert constants.DETECTOR_VARIANT in constants.SONICS_VARIANTS
