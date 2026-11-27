"""Similarity search over the policy index, restricted to selected sources.

With several sources the search runs once per source and merges the hits, so a source with many
similar chunks cannot crowd out the others.

Two ranking modes (setting RETRIEVAL_MODE, see docs/evaluation/retrieval_eval.md):
- vector: Chroma similarity search only (default).
- hybrid: LangChain's EnsembleRetriever fuses a BM25 ranking (exact words, e.g. "Partner
  Program") with the vector ranking (reciprocal rank fusion). The source filter is the same.
"""

import re
from functools import lru_cache

from langchain_classic.retrievers import EnsembleRetriever
from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document

from music_rights_agent.config import get_settings
from music_rights_agent.rag.ingest import HASH_KEY
from music_rights_agent.rag.store import COLLECTION, get_client, get_store

K_SINGLE_SOURCE = 4  # hits for a node with one source
K_PER_SOURCE = 2  # hits per source for a node with several sources
K_CANDIDATES = 8  # hybrid: each ranking (BM25, vector) hands this many chunks to the fusion
HYBRID_WEIGHTS = [0.5, 0.5]  # BM25, vector


class ScoredEnsemble(EnsembleRetriever):
    """EnsembleRetriever that also reports the fusion score of every returned chunk.

    The library only returns the documents in fused order. The score (stored in
    metadata["relevance_score"]) is the same reciprocal rank sum, scaled so that rank 1 in both
    rankings is 1.0. It says how high chunks ranked, not how similar they are: it is not
    comparable with the vector similarity of the other mode.
    """

    def weighted_reciprocal_rank(self, doc_lists: list[list[Document]]) -> list[Document]:
        fused = super().weighted_reciprocal_rank(doc_lists)
        best = sum(self.weights) / (self.c + 1)
        score: dict[str, float] = {}
        for weight, docs in zip(self.weights, doc_lists, strict=True):
            for rank, doc in enumerate(docs, 1):
                score[doc.page_content] = score.get(doc.page_content, 0.0) + weight / (
                    rank + self.c
                )
        return [
            Document(
                page_content=doc.page_content,
                metadata={**doc.metadata, "relevance_score": score[doc.page_content] / best},
            )
            for doc in fused
        ]


def tokenize(text: str) -> list[str]:
    """Lower-case words for BM25 (the library default splits on spaces and keeps the case)."""
    return re.findall(r"\w+", text.lower())


def _index_version() -> str:
    """Changes when the policy index is rebuilt (the BM25 index is cached per version)."""
    collection = get_client().get_collection(COLLECTION)
    return str((collection.metadata or {}).get(HASH_KEY))


@lru_cache(maxsize=16)
def _bm25(source: str | None, version: str) -> BM25Retriever:
    """BM25 over the chunks of one source (all sources if None), read from the Chroma index
    itself so that both rankings see exactly the same chunks."""
    stored = get_store().get(where={"source": source} if source else None)
    docs = [
        Document(page_content=text, metadata=meta)
        for text, meta in zip(stored["documents"], stored["metadatas"], strict=True)
    ]
    return BM25Retriever.from_documents(docs, preprocess_func=tokenize, k=K_CANDIDATES)


def hybrid_search(query: str, source: str | None, k: int) -> list[tuple[Document, float]]:
    """Top `k` chunks of one source (all sources if None): BM25 + vector, fused. Best first."""
    vector = get_store().as_retriever(
        search_kwargs={"k": K_CANDIDATES, **({"filter": {"source": source}} if source else {})}
    )
    ensemble = ScoredEnsemble(
        retrievers=[_bm25(source, _index_version()), vector], weights=HYBRID_WEIGHTS
    )
    hits = []
    for doc in ensemble.invoke(query)[:k]:
        meta = dict(doc.metadata)
        score = meta.pop("relevance_score")
        hits.append((Document(page_content=doc.page_content, metadata=meta), score))
    return hits


def search_policy(
    query: str, sources: list[str], k: int | None = None, mode: str | None = None
) -> list[tuple[Document, float]]:
    """Top `k` chunks per source (default: 4 for one source, 2 per source for several),
    merged and sorted by relevance. `mode` overrides the setting RETRIEVAL_MODE."""
    if k is None:
        k = K_SINGLE_SOURCE if len(sources) == 1 else K_PER_SOURCE
    mode = mode or get_settings().retrieval_mode
    hits: list[tuple[Document, float]] = []
    for source in sources:
        if mode == "hybrid":
            hits += hybrid_search(query, source, k)
        else:
            hits += get_store().similarity_search_with_relevance_scores(
                query, k=k, filter={"source": source}
            )
    return sorted(hits, key=lambda hit: hit[1], reverse=True)
