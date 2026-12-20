"""Stage G in the worker: which licensed reference songs sound similar (CLAP).

A thin wrapper of audio/similarity.py (the validated, tested service) that returns a stage result.
"""

import time

from music_rights_agent.audio.constants import MODEL_ID, MODEL_REVISION
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio_check import StyleStage


def style_stage(data: bytes, settings: Settings) -> StyleStage:
    started = time.time()
    try:
        from music_rights_agent.audio.similarity import find_similar

        similarity = find_similar(data, 3, settings=settings)
    except ModuleNotFoundError:  # torch, transformers or chromadb: the `audio` extra
        return StyleStage(
            status="unavailable", reason="The style model is not installed (uv sync --extra audio)."
        )
    return StyleStage(
        status="done", similarity=similarity, seconds=round(time.time() - started, 2),
        model_revision=f"{MODEL_ID}@{MODEL_REVISION[:7]}",
        reference_set=f"{similarity.reference_count} references",
    )
