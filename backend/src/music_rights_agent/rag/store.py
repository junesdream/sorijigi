"""Access to the persistent Chroma collection that holds the policy chunks.

Every Chroma collection of the app (policies, audio_refs) is reached through `get_client()`.
"""

import threading

import chromadb
from langchain_chroma import Chroma

from music_rights_agent.config import get_settings
from music_rights_agent.llm import get_embeddings

COLLECTION = "policies"
# Cosine distance suits normalized text embeddings; it can only be set when a collection is created.
DISTANCE_METADATA = {"hnsw:space": "cosine"}


_clients: dict[str, chromadb.ClientAPI] = {}
_clients_lock = threading.Lock()


def get_client() -> chromadb.ClientAPI:
    """The Chroma client of the data dir: one per process, created under a lock.

    chromadb 1.5 has a race when two threads create the FIRST client for the same path at the
    same moment (a check node searching the policies while an audio upload builds `audio_refs`):
    one creation stops the half-started shared system of the other and the clients fail with
    "'RustBindingsAPI' object has no attribute 'bindings'" or a KeyError. Creating the client once
    under a lock avoids it (and a new client per call only leaked references).
    """
    path = str(get_settings().chroma_dir)
    with _clients_lock:
        if path not in _clients:
            _clients[path] = chromadb.PersistentClient(path=path)
        return _clients[path]


def get_store(metadata: dict | None = None) -> Chroma:
    """Open the collection. Pass `metadata` only when creating it (ingest after delete);
    it is merged with the cosine distance setting. Without it, an existing collection is
    opened as is."""
    return Chroma(
        client=get_client(),
        collection_name=COLLECTION,
        embedding_function=get_embeddings(),
        collection_metadata={**DISTANCE_METADATA, **metadata} if metadata is not None else None,
    )


def get_chunk_texts(chunk_ids: list[str]) -> dict[str, str]:
    """Chunk text by chunk_id, read directly from the collection (no embedding call).
    Unknown ids are simply missing from the result."""
    unique_ids = list(dict.fromkeys(chunk_ids))
    result = get_client().get_collection(COLLECTION).get(ids=unique_ids, include=["documents"])
    return dict(zip(result["ids"], result["documents"] or [], strict=True))


def get_chunk_metadata(chunk_ids: list[str]) -> dict[str, dict]:
    """Chunk metadata (source, file, url, as_of, ...) by chunk_id. Unknown ids are missing."""
    if not chunk_ids:
        return {}
    unique_ids = list(dict.fromkeys(chunk_ids))
    result = get_client().get_collection(COLLECTION).get(ids=unique_ids, include=["metadatas"])
    metadatas = result["metadatas"] or []
    return {i: dict(m or {}) for i, m in zip(result["ids"], metadatas, strict=True)}
