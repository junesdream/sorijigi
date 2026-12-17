"""Stage D in the worker: does the upload follow the harmony of a reference, as a cover does?

A thin wrapper of audio/cover.py (chroma alignment against the pooled chroma of every reference)
that returns a stage result. With AUDIO_COVER_MELODY the melody line of Basic Pitch
(audio/melody.py) is searched too and the two scores are added. The index is the folder written by
`scripts/cover_index.py build` (chroma, melody and `references.json`); it is loaded once per
process. Non-commercial class: it runs only while AUDIO_NONCOMMERCIAL and AUDIO_COVER are on.
"""

import io
import json
import time
from functools import lru_cache
from pathlib import Path

from pydantic import ValidationError

from music_rights_agent.audio import embed
from music_rights_agent.audio.constants import COVER_MAX_SECONDS
from music_rights_agent.audio.spread import spread
from music_rights_agent.audio.stages import allowed
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio_check import CoverHint, CoverStage, ReferenceInfo

TOP = 3  # references shown
REFERENCES = "references.json"
REVISION = "essentia 2.1b6 HPCP + ChromaCrossSimilarity + CoverSongSimilarity"
HOW_TO_ENABLE = "uv sync --extra audio-cover (setup_audio.sh) and scripts/cover_index.py build"


@lru_cache(maxsize=1)
def _load(folder: str, melody_too: bool):
    from music_rights_agent.audio.cover import CoverIndex
    from music_rights_agent.audio.melody import MelodyIndex

    path = Path(folder)
    raw = json.loads((path / REFERENCES).read_text(encoding="utf-8"))
    references = {k: ReferenceInfo(id=k, **v) for k, v in raw.items()}
    return CoverIndex.load(path), MelodyIndex.load(path) if melody_too else None, references


def _unavailable(reason: str, started: float) -> CoverStage:
    return CoverStage(status="unavailable", reason=reason, seconds=round(time.time() - started, 2))


def cover_stage(data: bytes, settings: Settings) -> CoverStage:
    started = time.time()
    if not (allowed("D", settings) and settings.audio_cover):
        return _unavailable(
            "The cover search is switched off (AUDIO_COVER, and AUDIO_NONCOMMERCIAL: Essentia "
            "is AGPL).", started,
        )
    folder = settings.audio_cover_dir
    if not (folder / "cover.json").exists() or not (folder / REFERENCES).exists():
        return _unavailable(f"No cover index is built ({HOW_TO_ENABLE}).", started)
    try:
        from music_rights_agent.audio import cover, melody

        harmony, tune, references = _load(str(folder), settings.audio_cover_melody)
        wave, rate = embed.decode_mono(io.BytesIO(data))
        wave = wave[: int(COVER_MAX_SECONDS * rate)]
        z_d = spread(harmony.scores(cover.chroma(wave, rate)))
        z_e: dict[str, float] = {}
        if tune is not None:
            steps = melody.intervals(melody.notes(wave, rate))
            z_e = spread({n: melody.align(steps, r)
                          for n, r in zip(tune.names, tune.rows, strict=True)})
    except ModuleNotFoundError:  # essentia (or basic-pitch for the melody)
        return _unavailable(f"The cover search is not installed ({HOW_TO_ENABLE}).", started)
    except (ValueError, OSError, ValidationError) as exc:  # another version, damaged files
        return _unavailable(f"The cover index cannot be read ({type(exc).__name__}).", started)
    score = {n: z + z_e.get(n, 0.0) for n, z in z_d.items()}
    hints = []
    for name in sorted(score, key=score.get, reverse=True)[:TOP]:
        if name in references:  # indexed but without a description: not shown without its license
            hints.append(CoverHint(
                reference=references[name], score=round(score[name], 2),
                harmony=round(z_d[name], 2),
                melody=round(z_e[name], 2) if z_e else None,
            ))
    return CoverStage(
        status="done", hints=hints, query_seconds=round(len(wave) / rate, 2),
        seconds=round(time.time() - started, 2), model_revision=REVISION,
        reference_set=f"{len(harmony.names)} tracks", melody_used=bool(z_e),
    )

