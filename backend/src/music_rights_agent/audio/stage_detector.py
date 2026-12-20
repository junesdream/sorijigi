"""Stage F in the worker: does the SONICS detector flag typical Suno or Udio artefacts?

A thin wrapper of audio/detector.py that returns a stage result with the measured error rates of
the frozen evaluation (docs/evaluation/audio_detector.md) next to the score. Non-commercial class:
it runs only while AUDIO_NONCOMMERCIAL and AUDIO_DETECTOR are on. The result is owner-only
(schemas/audio_check.py).
"""

import io
import time

from music_rights_agent.audio.constants import DETECTOR_RATES, DETECTOR_THRESHOLD, DETECTOR_VARIANT
from music_rights_agent.audio.stages import allowed
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio_check import DetectorRates, DetectorStage

HOW_TO_ENABLE = "uv sync --extra audio --extra audio-detector"


def detector_stage(data: bytes, settings: Settings) -> DetectorStage:
    started = time.time()
    if not (allowed("F", settings) and settings.audio_detector):
        return DetectorStage(
            status="unavailable",
            reason="The detector is switched off (AUDIO_DETECTOR, and AUDIO_NONCOMMERCIAL: its "
                   "weights were trained on a non-commercial dataset).",
        )
    try:
        from music_rights_agent.audio.detector import load_detector
        from music_rights_agent.audio.embed import decode_mono

        detector = load_detector(DETECTOR_VARIANT, settings.audio_device)
        wave, rate = decode_mono(io.BytesIO(data))
        scored = detector.assess(wave, rate)
    except ModuleNotFoundError:  # torch, huggingface_hub or soxr
        return DetectorStage(
            status="unavailable", reason=f"The detector is not installed ({HOW_TO_ENABLE})."
        )
    except OSError:  # the weights could not be downloaded or read
        return DetectorStage(
            status="unavailable",
            reason="The detector's weights could not be loaded (first use downloads 75 MB).",
        )
    return DetectorStage(
        status="done", seconds=round(time.time() - started, 2), score=round(scored.score, 4),
        flagged=scored.score >= DETECTOR_THRESHOLD, threshold=DETECTOR_THRESHOLD,
        window_start_s=round(scored.window_start_s, 1),
        window_end_s=round(scored.window_end_s, 1), track_seconds=round(scored.track_seconds, 1),
        rates=DetectorRates(**DETECTOR_RATES), model_revision=detector.revision,
    )
