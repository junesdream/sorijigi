"""AUDIO_MODE=light: read format, duration, bitrate and tags of an uploaded file with mutagen.

Nothing the client says is trusted (not the file name, not the Content-Type): the format is read
from the file itself. The bytes stay in memory and are dropped when the request ends, so there
is no file to delete. mutagen is part of the core install (no torch, no soundfile).
"""

import io
import re

from mutagen import File
from mutagen.flac import FLAC
from mutagen.mp3 import MP3
from mutagen.wave import WAVE

from music_rights_agent.audio.errors import AudioValidationError
from music_rights_agent.schemas.audio import AudioFileInfo, AudioTags

FORMATS = {MP3: "MP3", FLAC: "FLAC", WAVE: "WAV"}  # the only types that are accepted
MAX_TAG_CHARS = 200
# FLAC (Vorbis comments) and ID3 (MP3, WAV) name the same tags differently.
TAG_KEYS = {"title": ("title", "TIT2"), "artist": ("artist", "TPE1"), "album": ("album", "TALB")}
CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f]+")


def _clean(value: object) -> str | None:
    text = CONTROL_CHARS.sub(" ", str(value)).strip()[:MAX_TAG_CHARS]
    return text or None


def _tag(audio: object, name: str) -> str | None:
    tags = getattr(audio, "tags", None)
    if tags is None:
        return None
    vorbis_key, id3_key = TAG_KEYS[name]
    value = tags.get(vorbis_key if isinstance(audio, FLAC) else id3_key)
    if isinstance(value, list):  # Vorbis comments hold a list of values
        value = value[0] if value else None
    return None if value is None else _clean(value)


def read_audio_info(data: bytes, max_bytes: int) -> AudioFileInfo:
    """Check size and type (from the content), then read the properties. Blocking (runs in a
    worker thread). Raises AudioValidationError."""
    if len(data) > max_bytes:
        raise AudioValidationError("too_large", f"The file is larger than {max_bytes // 2**20} MB.")
    if not data:
        raise AudioValidationError("unreadable", "The file is empty.")
    try:
        audio = File(io.BytesIO(data), options=list(FORMATS))
    except Exception as exc:  # a damaged or cut-off file of a known type
        raise AudioValidationError("unreadable", "The audio file could not be read.") from exc
    if audio is None:  # not a WAV, FLAC or MP3 (text, image, other audio, ...)
        raise AudioValidationError(
            "unsupported_format", "Unsupported file. Please upload a WAV, FLAC or MP3 file."
        )
    info = audio.info
    if not (info.length > 0 and info.sample_rate > 0 and info.channels > 0):
        raise AudioValidationError("unreadable", "The audio file contains no audio.")
    bitrate = getattr(info, "bitrate", 0) or 0
    return AudioFileInfo(
        format=FORMATS[type(audio)],
        duration_s=round(info.length, 2),
        sample_rate=info.sample_rate,
        channels=info.channels,
        size_bytes=len(data),
        bitrate_kbps=round(bitrate / 1000) or None,
        tags=AudioTags(**{name: _tag(audio, name) for name in TAG_KEYS}),
    )
