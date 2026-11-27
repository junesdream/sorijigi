"""Validation of an uploaded audio file, before anything is decoded or embedded.

Nothing the client says is trusted: not the file name, not the Content-Type. The size is checked
first (cheap), then the format is read from the file header with soundfile, then the duration.
"""

import io
from typing import Literal

import soundfile as sf

from music_rights_agent.config import Settings, get_settings
from music_rights_agent.schemas.audio import ValidatedAudio

ALLOWED_FORMATS = ("WAV", "FLAC", "MP3")
# Even a small, highly compressed file (silence in FLAC) can decode to a lot of memory. This caps
# what one embedding may allocate: 100 M samples = 400 MB as float32.
MAX_DECODED_SAMPLES = 100_000_000

ErrorCode = Literal["too_large", "unsupported_format", "too_short", "too_long", "unreadable"]


class AudioValidationError(Exception):
    """The upload cannot be used. `code` is stable (for the API), `message` is for people."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def validate_upload(data: bytes, settings: Settings | None = None) -> ValidatedAudio:
    """Check size, format (from the header) and duration. Raises AudioValidationError."""
    settings = settings or get_settings()
    if len(data) > settings.audio_max_bytes:
        raise AudioValidationError(
            "too_large", f"The file is larger than {settings.audio_max_bytes // 2**20} MB."
        )
    if not data:
        raise AudioValidationError("unreadable", "The file is empty.")
    try:
        info = sf.info(io.BytesIO(data))
    except Exception as exc:  # libsndfile does not recognize it (text, image, other audio, ...)
        raise AudioValidationError(
            "unsupported_format", "Unsupported file. Please upload a WAV, FLAC or MP3 file."
        ) from exc
    if info.format not in ALLOWED_FORMATS:
        raise AudioValidationError(
            "unsupported_format", f"{info.format} is not supported. Use WAV, FLAC or MP3."
        )
    if info.frames <= 0 or info.samplerate <= 0 or info.channels <= 0:
        raise AudioValidationError("unreadable", "The audio file contains no audio.")
    if info.duration < settings.audio_min_seconds:
        raise AudioValidationError(
            "too_short", f"The track must be at least {settings.audio_min_seconds:g} seconds long."
        )
    if info.duration > settings.audio_max_seconds:
        raise AudioValidationError(
            "too_long", f"The track must be at most {settings.audio_max_seconds:g} seconds long."
        )
    if info.frames * info.channels > MAX_DECODED_SAMPLES:
        raise AudioValidationError("too_large", "The audio would use too much memory to analyze.")
    try:  # the header can be fine while the data is damaged: read the first moment of audio
        with sf.SoundFile(io.BytesIO(data)) as handle:
            handle.read(frames=min(info.frames, info.samplerate), dtype="float32")
    except Exception as exc:
        raise AudioValidationError("unreadable", "The audio data could not be decoded.") from exc
    return ValidatedAudio(
        format=info.format,
        duration_s=round(info.duration, 2),
        sample_rate=info.samplerate,
        channels=info.channels,
        size_bytes=len(data),
    )
