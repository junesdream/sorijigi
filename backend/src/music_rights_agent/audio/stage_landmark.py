"""Stage B in the worker: search an upload in the landmark index of the reference collection.

The index is the folder written by `scripts/landmark_index.py build`: the hash table, and
`references.json` with the title, artist, license and link of every indexed track, so the folder
alone is what a worker needs. It is loaded once per process (400 MB) and kept.
"""

import io
import json
import time
from functools import lru_cache
from pathlib import Path

from pydantic import ValidationError

from music_rights_agent.audio import embed
from music_rights_agent.audio.constants import VENDORED_AUDFPRINT_COMMIT
from music_rights_agent.audio.landmark import LandmarkIndex
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio_check import LandmarkHint, LandmarkStage, ReferenceInfo

TOP = 3  # references shown
REFERENCES = "references.json"
REVISION = f"audfprint {VENDORED_AUDFPRINT_COMMIT[:7]}"


@lru_cache(maxsize=1)
def _load(folder: str) -> tuple[LandmarkIndex, dict[str, ReferenceInfo]]:
    path = Path(folder)
    index = LandmarkIndex.load(path)
    raw = json.loads((path / REFERENCES).read_text(encoding="utf-8"))
    return index, {k: ReferenceInfo(id=k, **v) for k, v in raw.items()}


def _unavailable(reason: str, started: float) -> LandmarkStage:
    return LandmarkStage(status="unavailable", reason=reason, seconds=time.time() - started)


def landmark_stage(data: bytes, settings: Settings) -> LandmarkStage:
    """The references whose landmarks line up with the upload, with the time ranges."""
    started = time.time()
    folder = settings.audio_landmark_dir
    if not (folder / "index.json").exists() or not (folder / REFERENCES).exists():
        return _unavailable(
            "No landmark index is built (cd backend && python scripts/landmark_index.py build).",
            started,
        )
    try:
        index, references = _load(str(folder))
    except (ValueError, OSError, ValidationError) as exc:  # another version, damaged files
        return _unavailable(f"The landmark index cannot be read ({type(exc).__name__}).", started)
    wave, rate = embed.decode_mono(io.BytesIO(data))
    hints = []
    for match in index.query(wave, rate, top=TOP):
        info = references.get(match.reference_id)
        if info is None:  # indexed but without a description: not shown without its license
            continue
        hints.append(LandmarkHint(
            reference=info, score=match.score, offset_s=match.offset_s,
            query_start_s=match.query_start_s, query_end_s=match.query_end_s,
            reference_start_s=match.reference_start_s, reference_end_s=match.reference_end_s,
        ))
    return LandmarkStage(
        status="done", hints=hints, query_seconds=round(len(wave) / rate, 2),
        seconds=round(time.time() - started, 2),
        model_revision=f"{REVISION}, density {index.density:g}",
        reference_set=f"{len(index.names)} tracks",
    )
