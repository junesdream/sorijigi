"""Stage A in the worker: ask AcoustID whether the upload is a released recording.

Non-commercial service: the stage runs only with AUDIO_NONCOMMERCIAL and an API key
(audio/stages.py). Only a fingerprint of the first 120 s and the duration leave the machine.
"""

import time

from music_rights_agent.audio.acoustid_lookup import from_settings
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio_check import AcoustidStage, ReleasedHint

REVISION = "chromaprint (fpcalc)"
SET = "AcoustID database"


def acoustid_stage(data: bytes, settings: Settings) -> AcoustidStage:
    started = time.time()
    lookup = from_settings(settings)
    if lookup is None:
        return AcoustidStage(
            status="unavailable", reason="Switched off: the AcoustID service is non-commercial "
            "(AUDIO_NONCOMMERCIAL and ACOUSTID_API_KEY).",
        )
    result = lookup.identify_bytes(data)
    seconds = round(time.time() - started, 2)
    if result.status == "unavailable":
        return AcoustidStage(status="unavailable", reason=result.reason, seconds=seconds)
    found = [
        ReleasedHint(recording_id=r.recording_id, title=r.title, artist=r.artist, score=r.score,
                     url=r.url)
        for r in result.recordings
    ]
    return AcoustidStage(
        status="done", recordings=found, seconds=seconds, model_revision=REVISION, reference_set=SET
    )
