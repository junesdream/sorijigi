"""Score bands of the audio hint: high / medium / low from the top-1 similarity score.

The limits are settings (AUDIO_BAND_HIGH, AUDIO_BAND_LOW), measured in
docs/evaluation/audio_eval.md. The band follows the score as shown (two decimals), so a hit
that reads 0.90 is never "medium". Bands are computed whenever a result is returned or read,
never trusted from storage, so changed limits also apply to results stored earlier.
No imports from the audio extra.
"""

import json

from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio import AudioSimilarity, Band


def band_of(score: float, settings: Settings) -> Band:
    """high: score >= AUDIO_BAND_HIGH; low: score < AUDIO_BAND_LOW; medium: in between."""
    if score >= settings.audio_band_high:
        return "high"
    return "low" if score < settings.audio_band_low else "medium"


def banded(data: dict, settings: Settings) -> dict:
    """The result as a dict (stored JSON or a model dump) with fresh `band` and `top_band`."""
    hits = [
        {**hit, "band": band_of(round(hit["score"], 2), settings)} for hit in data.get("hits", [])
    ]
    return {**data, "hits": hits, "top_band": hits[0]["band"] if hits else None}


def with_bands(audio: AudioSimilarity, settings: Settings) -> AudioSimilarity:
    """The same result with its bands recomputed from the current settings."""
    return AudioSimilarity.model_validate(banded(audio.model_dump(), settings))


def parse_stored(audio_json: str, settings: Settings) -> AudioSimilarity:
    """A stored result (runs.audio_json) with bands; rows stored before bands existed work too."""
    return AudioSimilarity.model_validate(banded(json.loads(audio_json), settings))
