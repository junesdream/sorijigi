"""Similarity search over the policy index, restricted to selected sources.

With several sources the search runs once per source and merges the hits, so a source with many
similar chunks cannot crowd out the others.

The defaults are the baseline: the vector search alone, k chunks per source. Two optional stages
(retrieval experiment, docs/evaluation/retrieval_experiment_plan.md) change one thing each:
REWRITE=llm rewrites the query before the search; RERANK=cross searches CANDIDATE_DEPTH chunks
per source and orders them with a cross-encoder. Both keep the size of the result (the node's k
per source), so only which chunks and in what order change. The chunking is the other switch
(CHUNKING, rag/chunking.py): it selects the collection that `get_store()` opens.
"""

import time
from collections import Counter

from langchain_core.documents import Document

from music_rights_agent.config import get_settings
from music_rights_agent.rag import trace
from music_rights_agent.rag.constants import CANDIDATE_DEPTH
from music_rights_agent.rag.rerank import Candidate, Scorer, rerank
from music_rights_agent.rag.rewrite import Rewriter
from music_rights_agent.rag.store import get_store
from music_rights_agent.schemas.retrieval import Hit, SearchTrace, StageTimings

K_SINGLE_SOURCE = 4  # hits for a node with one source
K_PER_SOURCE = 2  # hits per source for a node with several sources


def default_k(sources: list[str] | None) -> int:
    return K_SINGLE_SOURCE if not sources or len(sources) == 1 else K_PER_SOURCE


def vector_search(query: str, source: str | None, k: int) -> list[tuple[Document, float]]:
    """The k best chunks of one source (or of all chunks when `source` is None)."""
    store = get_store()
    if source is None:
        return store.similarity_search_with_relevance_scores(query, k=k)
    return store.similarity_search_with_relevance_scores(query, k=k, filter={"source": source})


def select(candidates: list[Candidate], sources: list[str] | None, k: int) -> list[Candidate]:
    """The first k of every source in ranked order (the first k overall without a filter)."""
    if sources is None:
        return candidates[:k]
    taken: Counter[str] = Counter()
    chosen = []
    for candidate in candidates:
        source = str(candidate.doc.metadata.get("source"))
        if taken[source] < k:
            taken[source] += 1
            chosen.append(candidate)
    return chosen


def _hit(candidate: Candidate) -> Hit:
    meta = candidate.doc.metadata
    return Hit(
        chunk_id=str(meta.get("chunk_id", "")), file=str(meta.get("file", "")),
        section=str(meta.get("section", "")), source=str(meta.get("source", "")),
        score=candidate.score, vector_score=candidate.vector_score,
        chars=len(candidate.doc.page_content),
    )


class RetrievalPipeline:
    def __init__(
        self, rerank_mode: str = "off", rewrite_mode: str = "off",
        rewriter: Rewriter | None = None, scorer: Scorer | None = None,
    ) -> None:
        self.rerank_mode = rerank_mode
        self.rewrite_mode = rewrite_mode
        self.rewriter = rewriter or Rewriter()
        self.scorer = scorer

    @classmethod
    def from_settings(cls) -> "RetrievalPipeline":
        settings = get_settings()
        return cls(settings.rerank, settings.rewrite)

    def run(
        self, query: str, sources: list[str] | None, k: int | None = None,
        depth: int | None = None, keep_ranked: bool = False,
    ) -> tuple[list[Candidate], SearchTrace]:
        """The node's chunks for a query, and what the search did. `depth` (an eval option)
        asks that many candidates per source regardless of the stages, so the whole ranked
        list is there to score (`keep_ranked` puts it in the trace)."""
        k_final = k if k is not None else default_k(sources)
        first_k = depth or (CANDIDATE_DEPTH if self.rerank_mode == "cross" else k_final)
        timings = StageTimings()
        search_text, rewrite_record = query, None
        if self.rewrite_mode == "llm":
            start = time.perf_counter()
            rewritten = self.rewriter(query, sources)
            timings.rewrite_ms = (time.perf_counter() - start) * 1000
            search_text, rewrite_record = rewritten.text, rewritten.record

        start = time.perf_counter()
        found: list[Candidate] = []
        for source in sources if sources is not None else [None]:
            found += [
                Candidate(doc, score, score)
                for doc, score in vector_search(search_text, source, first_k)
            ]
        found.sort(key=lambda c: c.score, reverse=True)
        timings.search_ms = (time.perf_counter() - start) * 1000

        rerank_record = None
        if self.rerank_mode == "cross":
            start = time.perf_counter()
            found, rerank_record = rerank(query, found, self.scorer)  # the question as asked
            timings.rerank_ms = (time.perf_counter() - start) * 1000

        chosen = select(found, sources, k_final)
        result = SearchTrace(
            query=query,
            rewritten_query=search_text if self.rewrite_mode == "llm" else None,
            sources=sources, chunking=get_settings().chunking, depth=first_k, k_final=k_final,
            hits=[_hit(c) for c in chosen],
            ranked=[_hit(c) for c in found] if keep_ranked else [],
            timings=timings, rewrite=rewrite_record, rerank=rerank_record,
        )
        return chosen, result


def search_policy(
    query: str, sources: list[str], k: int | None = None
) -> list[tuple[Document, float]]:
    """Top `k` chunks per source (default: 4 for one source, 2 per source for several),
    merged and sorted by relevance."""
    chosen, result = RetrievalPipeline.from_settings().run(query, sources, k)
    trace.emit(result)
    return [(c.doc, c.score) for c in chosen]
