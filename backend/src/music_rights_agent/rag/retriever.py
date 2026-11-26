"""Similarity search over the policy index, restricted to selected sources."""

from langchain_core.documents import Document

from music_rights_agent.rag.store import get_store


def search_policy(query: str, sources: list[str], k: int = 4) -> list[tuple[Document, float]]:
    return get_store().similarity_search_with_relevance_scores(
        query, k=k, filter={"source": {"$in": sources}}
    )
