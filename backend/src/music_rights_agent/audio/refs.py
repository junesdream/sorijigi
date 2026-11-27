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

COLLECTION = "audio_refs"
HASH_KEY = "audio_refs_hash"
DISTANCE_METADATA = {"hnsw:space": "cosine"}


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
    embeddings = np.load(directory / "embeddings.npy")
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


def _stored_hash(client: chromadb.ClientAPI) -> str | None:
    try:
        return (client.get_collection(COLLECTION).metadata or {}).get(HASH_KEY)
    except NotFoundError:
        return None


def build_collection(refs: AudioRefs, client: chromadb.ClientAPI, force: bool = False) -> bool:
    """(Re)build the collection if the refs changed. True when it was rebuilt."""
    current = refs_hash(refs)
    if not force and _stored_hash(client) == current:
        return False
    try:
        client.delete_collection(COLLECTION)
    except NotFoundError:
        pass
    collection = client.create_collection(
        COLLECTION, metadata={**DISTANCE_METADATA, HASH_KEY: current}
    )
    rows = searchable(refs.manifest)
    collection.add(
        ids=[t.id for _, t in rows],
        embeddings=center(refs.embeddings[[i for i, _ in rows]], refs.mean).tolist(),
        metadatas=[
            {"title": t.title, "artist": t.artist, "license": t.license, "url": t.url,
             "verified": t.verified}
            for _, t in rows
        ],
    )
    return True


def find_matches(
    client: chromadb.ClientAPI, query: np.ndarray, mean: np.ndarray, k: int = 3
) -> list[AudioMatch]:
    """The k most similar reference songs to an embedding (best first)."""
    collection = client.get_collection(COLLECTION)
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
    args = parser.parse_args()
    refs = load_refs(get_settings().audio_refs_dir)
    rebuilt = build_collection(refs, get_client(), force=args.force)
    count = len(refs.manifest.of_role("reference"))
    print(f"{count} references:", "rebuilt" if rebuilt else "skipped")


if __name__ == "__main__":
    main()
