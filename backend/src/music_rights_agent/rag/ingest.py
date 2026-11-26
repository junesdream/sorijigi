"""Load policy snapshots, chunk them per "##" section and (re)build the Chroma index."""

import argparse
import hashlib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import frontmatter
from chromadb.errors import NotFoundError
from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter

from music_rights_agent.config import get_settings
from music_rights_agent.rag.store import COLLECTION, get_client, get_store

HASH_KEY = "policies_hash"
_SPLITTER = MarkdownHeaderTextSplitter(
    headers_to_split_on=[("#", "doc_title"), ("##", "section")],
    strip_headers=False,
)


@dataclass
class IndexResult:
    rebuilt: bool
    chunks_per_source: dict[str, int]


def _to_metadata_value(value: object) -> str | int | float | bool:
    """Chroma only stores primitive metadata values (dates become ISO strings)."""
    if isinstance(value, str | int | float | bool):
        return value
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def load_chunks(policies_dir: Path) -> list[Document]:
    """One Document per "##" section of every policy snapshot."""
    chunks: list[Document] = []
    for path in sorted(policies_dir.glob("*.md")):
        post = frontmatter.load(path)
        base = {key: _to_metadata_value(value) for key, value in post.metadata.items()}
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


def policies_hash(policies_dir: Path, embedding_model: str) -> str:
    """Hash of all policy files plus the embedding model (a model change needs a rebuild)."""
    digest = hashlib.sha256(embedding_model.encode())
    for path in sorted(policies_dir.glob("*.md")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _stored_hash() -> str | None:
    try:
        collection = get_client().get_collection(COLLECTION)
    except NotFoundError:
        return None
    return (collection.metadata or {}).get(HASH_KEY)


def build_index(force: bool = False) -> IndexResult:
    settings = get_settings()
    chunks = load_chunks(settings.policies_dir)
    counts = dict(Counter(chunk.metadata["source"] for chunk in chunks))
    current = policies_hash(settings.policies_dir, settings.embedding_model)

    if not force and _stored_hash() == current:
        return IndexResult(rebuilt=False, chunks_per_source=counts)

    client = get_client()
    try:
        client.delete_collection(COLLECTION)
    except NotFoundError:
        pass
    store = get_store(metadata={HASH_KEY: current})
    store.add_documents(chunks, ids=[chunk.metadata["chunk_id"] for chunk in chunks])
    return IndexResult(rebuilt=True, chunks_per_source=counts)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the policy vector index.")
    parser.add_argument("--force", action="store_true", help="rebuild even if unchanged")
    args = parser.parse_args()

    result = build_index(force=args.force)
    for source, count in sorted(result.chunks_per_source.items()):
        print(f"{source}: {count} chunks")
    print("rebuilt" if result.rebuilt else "skipped")


if __name__ == "__main__":
    main()
