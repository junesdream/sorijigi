"""Access to the persistent Chroma collection that holds the policy chunks."""

import chromadb
from langchain_chroma import Chroma

from music_rights_agent.config import get_settings
from music_rights_agent.llm import get_embeddings

COLLECTION = "policies"
# Cosine distance suits normalized text embeddings; it can only be set when a collection is created.
DISTANCE_METADATA = {"hnsw:space": "cosine"}


def get_client() -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=str(get_settings().chroma_dir))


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
