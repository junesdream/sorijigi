"""The interface between the backend and whatever runs the audio stages, and the local worker.

The backend hands a worker the bytes of one upload and consumes the stage results as they finish
(an async iterator: a remote worker streams them back over HTTPS, a local one runs the stages in
threads). The backend does not know where the stages run, which is what lets a Modal worker
replace `LocalWorker` later without touching the job API (docs/design/audio_job_api.md).

A worker must not keep the audio after `check` returns, must not log it, and answers per stage:
a stage that cannot run says `unavailable`, one that breaks says `failed` with a reason that holds
no secret and no stack trace. Bands are not the worker's business (audio/check_bands.py).
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable
from typing import Protocol

from fastapi.concurrency import run_in_threadpool

from music_rights_agent.audio.constants import AUDIO_STAGE_TIMEOUT_S
from music_rights_agent.audio.stages import allowed, recognition_on, stems_wanted
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio_check import (
    AcoustidStage,
    CoverStage,
    DetectorStage,
    LandmarkStage,
    RecognitionStage,
    StageId,
    StageResult,
    StemsStage,
    StyleStage,
)

log = logging.getLogger(__name__)

StageFunction = Callable[[bytes, Settings], StageResult]
RESULT_TYPES = {
    "A": AcoustidStage, "A2": RecognitionStage, "B": LandmarkStage, "C": StemsStage,
    "D": CoverStage, "F": DetectorStage, "G": StyleStage,
}


class AudioWorker(Protocol):
    """What the job runner needs from a worker."""

    @property
    def stages(self) -> list[StageId]:
        """The stages this worker runs, in the order it answers."""
        ...

    def check(self, data: bytes) -> AsyncIterator[StageResult]:
        """Run the stages on one validated upload; yield each result when it is ready."""
        ...


def default_stages() -> dict[StageId, StageFunction]:
    """The stage functions, imported only when a worker is made (they pull in the audio extra)."""
    from music_rights_agent.audio.stage_acoustid import acoustid_stage
    from music_rights_agent.audio.stage_cover import cover_stage
    from music_rights_agent.audio.stage_detector import detector_stage
    from music_rights_agent.audio.stage_landmark import landmark_stage
    from music_rights_agent.audio.stage_recognition import recognition_stage
    from music_rights_agent.audio.stage_stems import stems_stage
    from music_rights_agent.audio.stage_style import style_stage

    return {"A": acoustid_stage, "A2": recognition_stage, "B": landmark_stage, "C": stems_stage,
            "D": cover_stage, "F": detector_stage, "G": style_stage}


class LocalWorker:
    """Runs the stages one after another in this process (CPU and RAM of this machine)."""

    def __init__(
        self,
        settings: Settings,
        functions: dict[StageId, StageFunction] | None = None,
        timeout_s: float = AUDIO_STAGE_TIMEOUT_S,
    ) -> None:
        self.settings = settings
        self.timeout_s = timeout_s
        self._functions = functions if functions is not None else default_stages()
        # decided once: `auto` may start the MPS probe, so a worker is made off the event loop
        self._stems = "C" in self._functions and allowed("C", settings) and stems_wanted(settings)

    @property
    def stages(self) -> list[StageId]:
        """A only where the non-commercial flag and a key are set; C (Demucs) where the flag is
        set and AUDIO_STEMS allows it (`auto`: only on a GPU, see `stems_wanted`); F only where
        AUDIO_DETECTOR is on too (its weights were trained on a non-commercial dataset, and it
        missed 98 % of the Suno tracks measured); D only where AUDIO_COVER is on too (Essentia is
        AGPL); B and G always (they say `unavailable` themselves when the index or the model is
        missing). C comes after B and G, the cheap stages: on the CPU it takes about as long as
        the audio. A2 only where AUDIO_RECOGNITION names a service and its token is set (paid,
        and it sends excerpts of the audio)."""
        offered: list[StageId] = ["A", "A2", "B", "F", "G", "D", "C"]
        on = {
            "A": allowed("A", self.settings) and bool(self.settings.acoustid_api_key),
            "A2": recognition_on(self.settings),
            "C": self._stems,
            "D": allowed("D", self.settings) and self.settings.audio_cover,
            "F": allowed("F", self.settings) and self.settings.audio_detector,
        }
        return [s for s in offered if s in self._functions and on.get(s, True)]

    async def check(self, data: bytes) -> AsyncIterator[StageResult]:
        for stage in self.stages:
            started = time.time()
            try:
                result = await asyncio.wait_for(
                    run_in_threadpool(self._functions[stage], data, self.settings), self.timeout_s
                )
            except TimeoutError:  # the thread cannot be stopped, but its result is dropped
                result = self._failed(stage, "The stage took too long.", started)
            except Exception as exc:
                log.exception("audio stage %s failed", stage)  # type only to the client
                result = self._failed(stage, f"The stage failed ({type(exc).__name__}).", started)
            yield result

    @staticmethod
    def _failed(stage: StageId, reason: str, started: float) -> StageResult:
        return RESULT_TYPES[stage](
            status="failed", reason=reason, seconds=round(time.time() - started, 2)
        )
