"""Stage A2 in the worker: ask a commercial recognition service about excerpts of the upload.

Off unless AUDIO_RECOGNITION names a service and its token is set (audio/recognition.py). The
excerpts are cut and encoded in memory and sent over HTTPS; nothing is written or kept.
"""

import io
import time

import httpx

from music_rights_agent.audio import embed
from music_rights_agent.audio.recognition import excerpts, from_settings, to_wav
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio_check import RecognitionStage

REVISION = "AudD standard endpoint"
SET = "AudD music database"


def recognition_stage(
    data: bytes, settings: Settings, transport: httpx.BaseTransport | None = None
) -> RecognitionStage:
    started = time.time()
    client = from_settings(settings, transport)
    if client is None:
        return RecognitionStage(
            status="unavailable",
            reason="Switched off: a paid service (AUDIO_RECOGNITION and AUDD_API_TOKEN).",
        )
    wave, rate = embed.decode_mono(io.BytesIO(data))
    cut = excerpts(wave, rate)
    if not cut:
        return RecognitionStage(status="unavailable", reason="The audio is too short to send.",
                                seconds=round(time.time() - started, 2))
    parts = ((s, round(s + len(w) / rate, 2), to_wav(w, rate)) for s, w in cut)
    result = client.identify(parts)
    seconds = round(time.time() - started, 2)
    if result.status == "unavailable":
        return RecognitionStage(status="unavailable", reason=result.reason, seconds=seconds,
                                excerpts=result.sent)
    return RecognitionStage(
        status="done", recordings=result.recordings, excerpts=result.sent, seconds=seconds,
        model_revision=REVISION, reference_set=SET,
    )
