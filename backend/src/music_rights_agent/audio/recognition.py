"""Stage A2: does a commercial recognition service know the upload? (AudD, standard endpoint)

Unlike stage A (AcoustID gets a fingerprint), this sends **audio**: a few 12 s excerpts of the
upload, each as a short WAV in one HTTPS request, never the whole file. The service fingerprints
and discards them (its terms and FAQ, docs/evaluation/audio_recognition_apis.md); nothing is kept
here. Off by default (AUDIO_RECOGNITION) and paid per request.

The HTTP transport is injectable (httpx), so tests run against a fake and no request is paid.
The token travels in the form body, never in a URL, and no reason text echoes an exception or a
response: both could hold it.
"""

import io
from collections.abc import Iterable

import httpx
import numpy as np
from pydantic import BaseModel, Field

from music_rights_agent.audio.constants import (
    AUDD_URL,
    RECOGNITION_AT,
    RECOGNITION_EXCERPT_S,
    RECOGNITION_MIN_S,
    RECOGNITION_RATE,
    RECOGNITION_TIMEOUT_S,
)
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio_check import RecognizedHint

# AudD's error codes for the token or the account (docs.audd.io): no further excerpt is sent.
ACCOUNT_ERRORS = {900, 901, 902, 904}
UNREACHABLE = "The recognition service could not be reached."
REFUSED = "The recognition service refused the request (token, plan or limit)."
UNREADABLE = "The recognition service could not read the excerpts."


class RecognitionResult(BaseModel):
    status: str = Field(pattern="^(done|unavailable)$")
    recordings: list[RecognizedHint] = Field(default_factory=list)
    reason: str = ""
    sent: int = 0  # requests made (each one is paid)


def excerpts(wave: np.ndarray, rate: int) -> list[tuple[float, np.ndarray]]:
    """(start in seconds, samples) of the excerpts to send: one per place in RECOGNITION_AT,
    12 s long, inside the track and without repeats; the whole track if it is shorter."""
    total = len(wave) / rate
    if total < RECOGNITION_MIN_S:
        return []
    if total <= RECOGNITION_EXCERPT_S:
        return [(0.0, wave)]
    starts: list[float] = []
    for share in RECOGNITION_AT:
        start = round(min(share * total, total - RECOGNITION_EXCERPT_S), 2)
        if all(abs(start - s) >= RECOGNITION_EXCERPT_S for s in starts):
            starts.append(start)
    size = int(RECOGNITION_EXCERPT_S * rate)
    return [(s, wave[int(s * rate) : int(s * rate) + size]) for s in starts]


def to_wav(wave: np.ndarray, rate: int) -> bytes:
    """A 16-bit mono WAV at RECOGNITION_RATE, in memory."""
    import soundfile as sf

    from music_rights_agent.audio.embed import resample

    buffer = io.BytesIO()
    sf.write(buffer, resample(wave, rate, RECOGNITION_RATE), RECOGNITION_RATE, format="WAV",
             subtype="PCM_16")
    return buffer.getvalue()


def _text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def parse_match(result: object, start: float, end: float) -> RecognizedHint | None:
    """The recording of one answer's `result`, or None (no match: null, an empty list, or an
    answer without title and artist). A list (other methods of the API) gives its first item."""
    if isinstance(result, list):
        result = result[0] if result else None
    if not isinstance(result, dict):
        return None
    title, artist = _text(result.get("title")), _text(result.get("artist"))
    if not (title and artist):
        return None
    link = _text(result.get("song_link"))
    return RecognizedHint(
        title=title, artist=artist, album=_text(result.get("album")),
        release_date=_text(result.get("release_date")), label=_text(result.get("label")),
        url=link if link and link.startswith("https://") else None,
        timecode=_text(result.get("timecode")), excerpt_start_s=start, excerpt_end_s=end,
    )


class AuddClient:
    """Asks AudD's standard endpoint about each excerpt, one request each."""

    def __init__(self, token: str, transport: httpx.BaseTransport | None = None,
                 url: str = AUDD_URL, timeout_s: float = RECOGNITION_TIMEOUT_S) -> None:
        if not token:
            raise ValueError("an AudD API token is required")
        self._token = token
        self._url = url
        self._client = httpx.Client(transport=transport, timeout=timeout_s)

    def _ask(self, wav: bytes) -> dict:
        response = self._client.post(
            self._url, data={"api_token": self._token},
            files={"file": ("excerpt.wav", wav, "audio/wav")},
        )
        response.raise_for_status()
        answer = response.json()
        if not isinstance(answer, dict):
            raise ValueError("not an object")
        return answer

    def identify(self, parts: Iterable[tuple[float, float, bytes]]) -> RecognitionResult:
        """`parts`: (start s, end s, WAV bytes). Recordings in the order found, one per title and
        artist; `unavailable` if the service cannot be used or read none of the excerpts."""
        found: dict[tuple[str, str], RecognizedHint] = {}
        sent = answered = 0
        try:
            for start, end, wav in parts:
                sent += 1
                try:
                    answer = self._ask(wav)
                except (httpx.HTTPError, ValueError):
                    return RecognitionResult(status="unavailable", reason=UNREACHABLE, sent=sent)
                if answer.get("status") != "success":
                    error = answer.get("error")
                    code = error.get("error_code") if isinstance(error, dict) else None
                    if code in ACCOUNT_ERRORS:
                        return RecognitionResult(status="unavailable", reason=REFUSED, sent=sent)
                    continue  # this excerpt only (e.g. too short to fingerprint)
                answered += 1
                hit = parse_match(answer.get("result"), start, end)
                if hit:
                    found.setdefault((hit.title.lower(), hit.artist.lower()), hit)
        finally:
            self._client.close()
        if sent and not answered:
            return RecognitionResult(status="unavailable", reason=UNREADABLE, sent=sent)
        return RecognitionResult(status="done", recordings=list(found.values()), sent=sent)


def from_settings(settings: Settings,
                  transport: httpx.BaseTransport | None = None) -> AuddClient | None:
    """The client, or None while the stage is switched off or has no token."""
    token = settings.audd_api_token.get_secret_value()
    if settings.audio_recognition != "audd" or not token:
        return None
    return AuddClient(token, transport=transport)
