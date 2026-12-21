"""Centered cosine similarity and top-k matches. Pure numpy: no torch, no model.

`find_similar` (bottom) is the service: validate an upload, embed it with the shared pipeline and
look up the nearest licensed references. It imports the audio extras only when it is called, so
this module stays importable (and the math testable) without torch, soundfile or scipy.

Raw cosine between CLAP embeddings of music is dominated by a direction every song shares.
Subtracting the mean embedding of the reference set removes it (docs/evaluation/audio_spike.md).
"""

from collections.abc import Callable
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    import chromadb

    from music_rights_agent.audio.refs import AudioRefs
    from music_rights_agent.config import Settings
    from music_rights_agent.schemas.audio import AudioSimilarity


def l2_normalize(x: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(x, axis=-1, keepdims=True)
    return x / np.where(norm == 0, 1.0, norm)


def reference_mean(embeddings: np.ndarray) -> np.ndarray:
    return embeddings.mean(axis=0)


def center(x: np.ndarray, mean: np.ndarray) -> np.ndarray:
    """Subtract the reference mean and normalize again: cosine of the result = centered cosine."""
    return l2_normalize(x - mean)


def centered_scores(query: np.ndarray, references: np.ndarray, mean: np.ndarray) -> np.ndarray:
    """Centered cosine of one query vector to every reference row."""
    return center(references, mean) @ center(query, mean)


def top_k(
    query: np.ndarray, references: np.ndarray, mean: np.ndarray, k: int = 3
) -> list[tuple[int, float]]:
    """(row index, score) of the k most similar references, best first."""
    scores = centered_scores(query, references, mean)
    order = np.argsort(-scores, kind="stable")[:k]
    return [(int(i), float(scores[i])) for i in order]


def find_similar(
    data: bytes,
    k: int = 3,
    *,
    embedder: Callable[[np.ndarray, int], np.ndarray] | None = None,
    refs: "AudioRefs | None" = None,
    client: "chromadb.ClientAPI | None" = None,
    settings: "Settings | None" = None,
    style: bool = False,
) -> "AudioSimilarity":
    """The k licensed references that sound most similar to an uploaded track, best first.

    A style hint only: each hit gets a band (audio/bands.py), never a verdict. The upload is
    validated first (size, format, duration) and handled in memory; nothing is written to disk.
    `embedder` (waveform, rate -> unit vector) defaults to the shared CLAP pipeline; tests pass a
    fake one. `style`: search stage G's set (data/audio_style, the landmark index's tracks, with
    its own band limits) instead of full mode's 28 references.
    """
    import io

    from music_rights_agent.audio import embed
    from music_rights_agent.audio.validation import validate_upload
    from music_rights_agent.config import get_settings

    settings = settings or get_settings()
    validate_upload(data, settings)
    wave, rate = embed.decode_mono(io.BytesIO(data))
    return find_similar_wave(
        wave, rate, k, embedder=embedder, refs=refs, client=client, settings=settings, style=style
    )


def find_similar_wave(
    wave: np.ndarray,
    rate: int,
    k: int = 3,
    *,
    embedder: Callable[[np.ndarray, int], np.ndarray] | None = None,
    refs: "AudioRefs | None" = None,
    client: "chromadb.ClientAPI | None" = None,
    settings: "Settings | None" = None,
    style: bool = False,
) -> "AudioSimilarity":
    """`find_similar` for a waveform that is already decoded (a stem, for instance)."""
    from music_rights_agent.audio import embed
    from music_rights_agent.audio.bands import band_of
    from music_rights_agent.audio.constants import MODEL_ID
    from music_rights_agent.audio.refs import (
        COLLECTION,
        STYLE_COLLECTION,
        build_collection,
        find_matches,
        load_refs,
        searchable,
    )
    from music_rights_agent.config import get_settings
    from music_rights_agent.rag.store import get_client
    from music_rights_agent.schemas.audio import AudioSimilarity, SimilarityHit

    settings = settings or get_settings()
    name = STYLE_COLLECTION if style else COLLECTION
    refs = refs or load_refs(settings.audio_style_dir if style else settings.audio_refs_dir)
    client = client or get_client()
    build_collection(refs, client, name=name)  # no-op when the collection is up to date

    vector = (embedder or embed.embed_waveform)(wave, rate)
    matches = find_matches(client, vector, refs.mean, k, name=name)
    hits = sorted(
        (
            SimilarityHit(
                title=m.title, artist=m.artist, license=m.license, url=m.url,
                score=round(m.score, 2),  # the shown score decides the band
                band=band_of(round(m.score, 2), settings, name),
            )
            for m in matches
        ),
        key=lambda hit: -hit.score,
    )
    return AudioSimilarity(
        hits=hits, model=MODEL_ID, reference_count=len(searchable(refs.manifest)),
        top_band=hits[0].band if hits else None, collection=name,
    )
