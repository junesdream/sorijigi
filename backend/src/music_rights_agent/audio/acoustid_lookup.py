"""Stage A: is the upload a recording that the AcoustID database knows?

Chromaprint (`fpcalc`, a separate binary) fingerprints the first 120 s of the file and the
AcoustID web service answers with the MusicBrainz recordings that carry the same fingerprint.
It finds a *released* recording (also re-encoded, quieter, cut at the end); it says nothing about
a cover, a remix, a sample, or a track that was never submitted (docs/evaluation/audio_acoustid.md).

The service is free for non-commercial use only (docs/design/audio_licences.md), so `from_settings`
returns None unless `AUDIO_NONCOMMERCIAL` is on and the key is set. Only the fingerprint and the
duration leave the machine, never the audio. pyacoustid (extra `audio-acoustid`) does the HTTP and
the rate limit (3 requests per second); the fingerprinter and the lookup are injectable, so tests
need neither the binary nor the network.
"""

import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from music_rights_agent.audio.constants import (
    ACOUSTID_MAX_SECONDS,
    ACOUSTID_MIN_SCORE,
    ACOUSTID_TIMEOUT_S,
    ACOUSTID_URL,
)
from music_rights_agent.audio.stages import allowed
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio import AcoustidResult, ReleasedRecording

Fingerprinter = Callable[[str, int], tuple[float, Any]]  # (path, max seconds) -> (duration, fp)
Lookup = Callable[..., dict]  # pyacoustid's lookup(apikey, fp, duration, meta=, timeout=)


def _pyacoustid() -> Any:
    """The module, with the lookup pointed at https (its default is plain http)."""
    import acoustid

    acoustid.set_base_url(ACOUSTID_URL)
    return acoustid


class AcoustidLookup:
    """Fingerprints a file and asks AcoustID which recordings share the fingerprint."""

    def __init__(
        self,
        api_key: str,
        min_score: float = ACOUSTID_MIN_SCORE,
        timeout_s: float = ACOUSTID_TIMEOUT_S,
        fingerprinter: Fingerprinter | None = None,
        lookup: Lookup | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("an AcoustID application key is required")
        self.api_key = api_key
        self.min_score = min_score
        self.timeout_s = timeout_s
        self._fingerprinter = fingerprinter
        self._lookup = lookup

    def _tools(self) -> tuple[Fingerprinter, Lookup, tuple[type[Exception], ...]]:
        if self._fingerprinter and self._lookup:
            return self._fingerprinter, self._lookup, (OSError, ValueError, KeyError, TypeError)
        lib = _pyacoustid()

        def fingerprint(path: str, seconds: int) -> tuple[float, Any]:
            return lib.fingerprint_file(path, maxlength=seconds, force_fpcalc=True)

        return (
            self._fingerprinter or fingerprint,
            self._lookup or lib.lookup,
            (lib.AcoustidError, OSError, ValueError, KeyError, TypeError),
        )

    def identify(self, path: str | Path) -> AcoustidResult:
        """The known recordings with a score of at least `min_score`, best first."""
        fingerprinter, lookup, failures = self._tools()
        try:
            duration, fp = fingerprinter(str(path), ACOUSTID_MAX_SECONDS)
        except failures as exc:
            return AcoustidResult(status="unavailable", reason=f"fingerprint failed: {exc}")
        try:
            answer = lookup(
                self.api_key, fp, duration, meta=["recordings"], timeout=self.timeout_s
            )
            found = self.parse(answer, self.min_score)
        except failures as exc:
            reason = str(exc).replace(self.api_key, "***")
            return AcoustidResult(
                status="unavailable", duration_s=duration, reason=f"lookup failed: {reason}"
            )
        return AcoustidResult(
            status="match" if found else "no_match", recordings=found, duration_s=duration
        )

    def identify_bytes(self, data: bytes) -> AcoustidResult:
        """The same for an uploaded file: `fpcalc` needs a file, so the bytes are written to a
        temporary folder that is removed when the call ends (nothing is kept)."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "upload"
            path.write_bytes(data)
            return self.identify(path)

    def identify_wave(self, wave: np.ndarray, rate: int) -> AcoustidResult:
        """The same for audio in memory (evaluations): written to a temporary WAV for fpcalc."""
        import soundfile as sf

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "query.wav")
            sf.write(path, wave, rate, subtype="PCM_16")
            return self.identify(path)

    @staticmethod
    def parse(answer: dict, min_score: float) -> list[ReleasedRecording]:
        """Recordings of a lookup answer with score >= min_score; one entry per recording id."""
        if answer.get("status") != "ok":
            raise ValueError(f"AcoustID answered with status {answer.get('status')!r}")
        best: dict[str, ReleasedRecording] = {}
        for result in answer.get("results", []):
            score = float(result["score"])
            for recording in result.get("recordings", []):
                artists = recording.get("artists") or []
                artist = "".join(a["name"] + a.get("joinphrase", "") for a in artists) or None
                found = ReleasedRecording(
                    recording_id=recording["id"],
                    title=recording.get("title"),
                    artist=artist,
                    score=min(max(score, 0.0), 1.0),
                )
                if found.score >= min_score and (
                    found.recording_id not in best or found.score > best[found.recording_id].score
                ):
                    best[found.recording_id] = found
        return sorted(best.values(), key=lambda r: r.score, reverse=True)


def from_settings(settings: Settings) -> AcoustidLookup | None:
    """The stage, or None while the non-commercial flag or the key is missing."""
    if not (allowed("A", settings) and settings.acoustid_api_key):
        return None
    return AcoustidLookup(settings.acoustid_api_key)
