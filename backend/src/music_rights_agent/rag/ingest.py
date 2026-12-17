"""Load policy snapshots, chunk them and (re)build the Chroma index.

The baseline chunking is one chunk per "##" section (collection `policies`). CHUNKING=overlap,
heading or semantic (rag/chunking.py) build their own collection from the raw markdown."""

import argparse
import hashlib
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import frontmatter
from chromadb.errors import NotFoundError
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import MarkdownHeaderTextSplitter

from music_rights_agent.config import get_settings
from music_rights_agent.llm import get_embeddings
from music_rights_agent.rag.chunking import chunk_policies, chunking_signature, metadata_value
from music_rights_agent.rag.constants import CHUNKINGS
from music_rights_agent.rag.store import collection_name, get_client, get_store

HASH_KEY = "policies_hash"
_SPLITTER = MarkdownHeaderTextSplitter(
    headers_to_split_on=[("#", "doc_title"), ("##", "section")],
    strip_headers=False,
)


@dataclass
class IndexResult:
    rebuilt: bool
    chunks_per_source: dict[str, int]
    collection: str = ""
    chunking: str = "section"
    chunk_count: int = 0
    build_seconds: float = 0.0  # 0 when the index was up to date


def load_chunks(
    policies_dir: Path, chunking: str = "section", embeddings: Embeddings | None = None
) -> list[Document]:
    """The chunks of every policy snapshot: by default one Document per "##" section."""
    if chunking != "section":
        return chunk_policies(policies_dir, chunking, embeddings).documents
    chunks: list[Document] = []
    for path in sorted(policies_dir.glob("*.md")):
        post = frontmatter.load(path)
        base = {key: metadata_value(value) for key, value in post.metadata.items()}
        sections = [s for s in _SPLITTER.split_text(post.content) if "section" in s.metadata]
        for n, split in enumerate(sections):
            metadata = {
                **base,
                "section": split.metadata["section"],
                "file": path.name,
                "chunk_id": f"{path.stem}::{n}",
            }
            chunks.append(Document(page_content=split.page_content, metadata=metadata))
    return chunks


def policies_hash(policies_dir: Path, embedding_model: str, chunking: str = "section") -> str:
    """Hash of all policy files plus the embedding model (a model change needs a rebuild) and the
    chunker settings. The baseline chunking adds nothing, so its hash is what it always was."""
    digest = hashlib.sha256(embedding_model.encode())
    digest.update(chunking_signature(chunking).encode())
    for path in sorted(policies_dir.glob("*.md")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _stored_hash(chunking: str) -> str | None:
    try:
        collection = get_client().get_collection(collection_name(chunking))
    except NotFoundError:
        return None
    return (collection.metadata or {}).get(HASH_KEY)


def build_index(force: bool = False, chunking: str | None = None) -> IndexResult:
    """Build the collection of `chunking` (default: the CHUNKING setting) if it is not current."""
    settings = get_settings()
    chunking = chunking or settings.chunking
    name = collection_name(chunking)
    current = policies_hash(settings.policies_dir, settings.embedding_model, chunking)
    if not force and _stored_hash(chunking) == current:
        if chunking == "section":
            chunks = load_chunks(settings.policies_dir)
            counts = dict(Counter(chunk.metadata["source"] for chunk in chunks))
            return IndexResult(False, counts, name, chunking, len(chunks))
        stored = get_client().get_collection(name).get(include=["metadatas"])
        counts = dict(Counter(m["source"] for m in stored["metadatas"] or []))
        return IndexResult(False, counts, name, chunking, len(stored["ids"]))

    start = time.perf_counter()
    embeddings = get_embeddings() if chunking == "semantic" else None
    chunks = load_chunks(settings.policies_dir, chunking, embeddings)
    counts = dict(Counter(chunk.metadata["source"] for chunk in chunks))
    client = get_client()
    try:
        client.delete_collection(name)
    except NotFoundError:
        pass
    store = get_store(
        metadata={HASH_KEY: current, "chunking": chunking, "chunker": chunking_signature(chunking)},
        chunking=chunking,
    )
    store.add_documents(chunks, ids=[chunk.metadata["chunk_id"] for chunk in chunks])
    return IndexResult(True, counts, name, chunking, len(chunks), time.perf_counter() - start)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the policy vector index.")
    parser.add_argument("--force", action="store_true", help="rebuild even if unchanged")
    parser.add_argument(
        "--chunking", choices=CHUNKINGS, help="build this chunking (default: the CHUNKING setting)"
    )
    args = parser.parse_args()

    result = build_index(force=args.force, chunking=args.chunking)
    for source, count in sorted(result.chunks_per_source.items()):
        print(f"{source}: {count} chunks")
    print("rebuilt" if result.rebuilt else "skipped")


if __name__ == "__main__":
    main()
