"""Stage G in the worker: which licensed reference songs sound similar (CLAP).

A thin wrapper of audio/similarity.py (the validated, tested service) that returns a stage result.
It searches stage G's set (data/audio_style: the same tracks as the landmark index, with its own
band limits) once that is built (scripts/style_refs.py), else full mode's 28 references.
"""

import time

from music_rights_agent.audio.constants import MODEL_ID, MODEL_REVISION
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio_check import StyleStage


def style_stage(data: bytes, settings: Settings) -> StyleStage:
    started = time.time()
    try:
        from music_rights_agent.audio.similarity import find_similar

        style = (settings.audio_style_dir / "manifest.json").exists()
        similarity = find_similar(data, 3, settings=settings, style=style)
    except ModuleNotFoundError:  # torch, transformers or chromadb: the `audio` extra
        return StyleStage(
            status="unavailable", reason="The style model is not installed (uv sync --extra audio)."
        )
    return StyleStage(
        status="done", similarity=similarity, seconds=round(time.time() - started, 2),
        model_revision=f"{MODEL_ID}@{MODEL_REVISION[:7]}",
        reference_set=f"{similarity.reference_count} references",
    )
