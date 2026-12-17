"""RERANK=cross: score the candidates of a search with a cross-encoder and put them in that order.

The scorer is `llm.get_reranker()` (local weights, loaded at the first call). A scorer is any
object with `model_id`, `revision` and `score(query, texts)`; the tests use a fake one."""

from dataclasses import dataclass, replace
from typing import Protocol

from langchain_core.documents import Document

from music_rights_agent.llm import RerankScores, get_reranker
from music_rights_agent.schemas.retrieval import RerankRecord


@dataclass(frozen=True)
class Candidate:
    doc: Document
    score: float  # what the list is ranked by: the vector relevance, or the rerank score
    vector_score: float


class Scorer(Protocol):
    model_id: str
    revision: str

    def score(self, query: str, texts: list[str]) -> RerankScores: ...


def rerank(
    query: str, candidates: list[Candidate], scorer: Scorer | None = None
) -> tuple[list[Candidate], RerankRecord]:
    """The candidates sorted by the cross-encoder's score, best first (equal scores keep their
    vector order)."""
    scorer = scorer or get_reranker()
    result = scorer.score(query, [c.doc.page_content for c in candidates])
    rescored = [replace(c, score=s) for c, s in zip(candidates, result.scores, strict=True)]
    rescored.sort(key=lambda c: c.score, reverse=True)
    record = RerankRecord(
        model_id=scorer.model_id, revision=scorer.revision, pairs=len(candidates),
        longer_than_max=result.longer_than_max,
    )
    return rescored, record
