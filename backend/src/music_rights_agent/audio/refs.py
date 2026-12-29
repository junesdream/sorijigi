"""The reference collection: manifest + embeddings on disk -> ChromaDB collection "audio_refs".

data/audio_refs/ holds manifest.json (tracks), embeddings.npy (one row per track, same order) and
mean.npy (mean of the reference rows). Chroma stores the *centered* reference vectors, so its
cosine distance is the centered cosine of similarity.py. Only role "reference" tracks go in;
"heldout" tracks stay out (evaluation negatives), and so do references whose license page could
not be verified (verified=false). Rebuilding is idempotent like the policy ingest.
"""

import argparse
import hashlib
from dataclasses import dataclass
from pathlib import Path

import chromadb
import numpy as np
from chromadb.errors import NotFoundError

from music_rights_agent.audio.similarity import center
from music_rights_agent.config import get_settings
from music_rights_agent.schemas.audio import AudioMatch, AudioRef, AudioRefManifest

COLLECTION = "audio_refs"  # full mode's 28 references (data/audio_refs)
STYLE_COLLECTION = "audio_style"  # stage G: the landmark index's tracks (data/audio_style)
HASH_KEY = "audio_refs_hash"
DISTANCE_METADATA = {"hnsw:space": "cosine"}
BATCH = 1000  # rows per add: Chroma caps the size of one batch


@dataclass
class AudioRefs:
    manifest: AudioRefManifest
    embeddings: np.ndarray  # (tracks, dim), unit vectors
    mean: np.ndarray  # (dim,), mean of the reference rows


def searchable(manifest: AudioRefManifest) -> list[tuple[int, AudioRef]]:
    """(row, track) of the references a user may be matched against: role reference AND verified."""
    return [
        (i, t) for i, t in enumerate(manifest.tracks) if t.role == "reference" and t.verified
    ]


def load_refs(directory: Path) -> AudioRefs:
    text = (directory / "manifest.json").read_text("utf-8")
    manifest = AudioRefManifest.model_validate_json(text)
    # float32 to compute with; stage G's large set is stored as float16 (the scores are shown with
    # two decimals). Loading is pickle-free: allow_pickle stays off.
    embeddings = np.load(directory / "embeddings.npy").astype(np.float32)
    mean = np.load(directory / "mean.npy")
    if embeddings.ndim != 2 or embeddings.shape[0] != len(manifest.tracks):
        raise ValueError("embeddings.npy must have one row per manifest track")
    if mean.shape != (embeddings.shape[1],):
        raise ValueError("mean.npy does not match the embedding size")
    return AudioRefs(manifest, embeddings, mean)


def refs_hash(refs: AudioRefs) -> str:
    """Changes when the manifest, the vectors or the model revision change."""
    digest = hashlib.sha256(refs.manifest.model_dump_json().encode())
    digest.update(",".join(t.id for _, t in searchable(refs.manifest)).encode())  # the filter
    digest.update(np.ascontiguousarray(refs.embeddings).tobytes())
    digest.update(np.ascontiguousarray(refs.mean).tobytes())
    return digest.hexdigest()


def _stored_hash(client: chromadb.ClientAPI, name: str) -> str | None:
    try:
        return (client.get_collection(name).metadata or {}).get(HASH_KEY)
    except NotFoundError:
        return None


def build_collection(
    refs: AudioRefs, client: chromadb.ClientAPI, force: bool = False, name: str = COLLECTION
) -> bool:
    """(Re)build the collection if the refs changed. True when it was rebuilt."""
    current = refs_hash(refs)
    if not force and _stored_hash(client, name) == current:
        return False
    try:
        client.delete_collection(name)
    except NotFoundError:
        pass
    collection = client.create_collection(
        name, metadata={**DISTANCE_METADATA, HASH_KEY: current}
    )
    rows = searchable(refs.manifest)
    for start in range(0, len(rows), BATCH):
        _add(collection, refs, rows[start: start + BATCH])
    return True


def _add(
    collection: chromadb.Collection, refs: AudioRefs, rows: list[tuple[int, AudioRef]]
) -> None:
    collection.add(
        ids=[t.id for _, t in rows],
        embeddings=center(refs.embeddings[[i for i, _ in rows]], refs.mean).tolist(),
        metadatas=[
            {"title": t.title, "artist": t.artist, "license": t.license, "url": t.url,
             "verified": t.verified}
            for _, t in rows
        ],
    )


def find_matches(
    client: chromadb.ClientAPI, query: np.ndarray, mean: np.ndarray, k: int = 3,
    name: str = COLLECTION,
) -> list[AudioMatch]:
    """The k most similar reference songs to an embedding (best first)."""
    collection = client.get_collection(name)
    result = collection.query(
        query_embeddings=[center(query, mean).tolist()],
        n_results=min(k, collection.count()),
        include=["metadatas", "distances"],
    )
    return [
        AudioMatch(id=i, score=1.0 - d, **m)
        for i, m, d in zip(
            result["ids"][0], result["metadatas"][0], result["distances"][0], strict=True
        )
    ]


def main() -> None:
    from music_rights_agent.rag.store import get_client

    parser = argparse.ArgumentParser(description="Load the audio reference collection into Chroma.")
    parser.add_argument("--force", action="store_true", help="rebuild even if unchanged")
    parser.add_argument("--style", action="store_true", help="stage G's set (data/audio_style)")
    args = parser.parse_args()
    settings = get_settings()
    refs = load_refs(settings.audio_style_dir if args.style else settings.audio_refs_dir)
    name = STYLE_COLLECTION if args.style else COLLECTION
    rebuilt = build_collection(refs, get_client(), force=args.force, name=name)
    count = len(refs.manifest.of_role("reference"))
    print(f"{count} references:", "rebuilt" if rebuilt else "skipped")


if __name__ == "__main__":
    main()
