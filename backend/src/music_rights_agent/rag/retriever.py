"""Similarity search over the policy index, restricted to selected sources.

With several sources the search runs once per source and merges the hits, so a source with many
similar chunks cannot crowd out the others.
"""

from langchain_core.documents import Document

from music_rights_agent.rag.store import get_store

K_SINGLE_SOURCE = 4  # hits for a node with one source
K_PER_SOURCE = 2  # hits per source for a node with several sources


def search_policy(
    query: str, sources: list[str], k: int | None = None
) -> list[tuple[Document, float]]:
    """Top `k` chunks per source (default: 4 for one source, 2 per source for several),
    merged and sorted by relevance."""
    if k is None:
        k = K_SINGLE_SOURCE if len(sources) == 1 else K_PER_SOURCE
    store = get_store()
    hits: list[tuple[Document, float]] = []
    for source in sources:
        hits += store.similarity_search_with_relevance_scores(
            query, k=k, filter={"source": source}
        )
    return sorted(hits, key=lambda hit: hit[1], reverse=True)
