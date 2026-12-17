"""The retrieval pipeline (rag/retriever.py): flags off = the baseline, rerank, rewrite, trace."""

from dataclasses import dataclass

import pytest
from langchain_core.documents import Document

from music_rights_agent.config import get_settings
from music_rights_agent.llm import RerankScores
from music_rights_agent.rag import retriever, trace
from music_rights_agent.rag.rewrite import CachedRewrite, Rewrite, RewriteCache, Rewriter
from music_rights_agent.schemas.retrieval import RewriteRecord

POOL = 6


class PoolStore:
    """`POOL` chunks per source, scores falling with the index; records every call."""

    def __init__(self, sources=("a", "b")) -> None:
        self.sources = sources
        self.calls: list[tuple[str, int, dict | None]] = []

    def similarity_search_with_relevance_scores(self, query, k, filter=None):
        self.calls.append((query, k, filter))
        wanted = [filter["source"]] if filter else list(self.sources)
        found = [
            (Document(page_content=f"{s}-{i} " + "x" * i, metadata={
                "source": s, "chunk_id": f"{s}::{i}", "file": f"{s}.md", "section": f"S{i}"}),
             round(0.9 - i * 0.05 - (0.01 if s == "b" else 0), 4))
            for s in wanted for i in range(POOL)
        ]
        found.sort(key=lambda pair: pair[1], reverse=True)
        return found[:k]


@pytest.fixture
def store(monkeypatch) -> PoolStore:
    fake = PoolStore()
    monkeypatch.setattr(retriever, "get_store", lambda: fake)
    return fake


@dataclass
class ReverseScorer:
    """A fake cross-encoder: the later a chunk is in the vector order, the better it scores."""

    model_id: str = "fake/reranker"
    revision: str = "0" * 40
    seen: tuple[str, list[str]] | None = None

    def score(self, query: str, texts: list[str]) -> RerankScores:
        self.seen = (query, texts)
        return RerankScores([float(i) / 100 for i in range(len(texts))], longer_than_max=1)


def test_the_settings_default_to_the_baseline() -> None:
    settings = get_settings()

    assert (settings.rerank, settings.rewrite, settings.chunking) == ("off", "off", "section")


def test_the_baseline_pipeline_asks_the_old_k_per_source(store) -> None:
    chosen, result = retriever.RetrievalPipeline().run("q", ["a", "b"])

    assert [(k, f) for _, k, f in store.calls] == [(2, {"source": "a"}), (2, {"source": "b"})]
    assert len(chosen) == 4
    assert result.depth == 2 and result.k_final == 2
    assert result.rewrite is None and result.rerank is None
    assert result.ranked == []  # only on request


def test_search_policy_is_the_baseline_search(store) -> None:
    hits = retriever.search_policy("q", ["a"])

    assert [(k, f) for _, k, f in store.calls] == [(4, {"source": "a"})]
    assert [d.metadata["chunk_id"] for d, _ in hits] == ["a::0", "a::1", "a::2", "a::3"]


def test_depth_20_then_the_node_k_equals_the_baseline(store) -> None:
    plain, _ = retriever.RetrievalPipeline().run("q", ["a", "b"])
    deep, result = retriever.RetrievalPipeline().run(
        "q", ["a", "b"], depth=20, keep_ranked=True
    )

    assert [c.doc.metadata["chunk_id"] for c in deep] == [c.doc.metadata["chunk_id"] for c in plain]
    assert len(result.ranked) == 2 * POOL  # the whole pool, in ranked order
    scores = [h.score for h in result.ranked]
    assert scores == sorted(scores, reverse=True)


def test_without_a_filter_one_search_over_all_chunks(store) -> None:
    chosen, result = retriever.RetrievalPipeline().run("q", None, k=4)

    assert store.calls == [("q", 4, None)]
    assert len(chosen) == 4 and result.sources is None


def test_rerank_asks_the_candidate_depth_and_keeps_the_final_k(store) -> None:
    scorer = ReverseScorer()
    pipeline = retriever.RetrievalPipeline(rerank_mode="cross", scorer=scorer)

    chosen, result = pipeline.run("the question", ["a"])

    assert store.calls == [("the question", 20, {"source": "a"})]  # one search, depth 20
    assert len(chosen) == 4  # the node's k
    assert [c.doc.metadata["chunk_id"] for c in chosen] == ["a::5", "a::4", "a::3", "a::2"]
    assert chosen[0].score > chosen[1].score  # the reranker's score ranks
    assert chosen[0].vector_score < chosen[1].vector_score  # the vector score is kept apart
    assert result.rerank is not None and result.rerank.pairs == POOL
    assert result.rerank.longer_than_max == 1
    assert result.timings.rerank_ms >= 0


def test_rerank_keeps_the_per_source_quota(store) -> None:
    pipeline = retriever.RetrievalPipeline(rerank_mode="cross", scorer=ReverseScorer())

    chosen, _ = pipeline.run("q", ["a", "b"])

    sources = [c.doc.metadata["source"] for c in chosen]
    assert sources.count("a") == 2 and sources.count("b") == 2


def test_rerank_scores_the_question_as_asked_not_the_rewrite(store) -> None:
    scorer = ReverseScorer()

    class Fixed(Rewriter):
        def __call__(self, query, sources):
            return Rewrite("policy wording", RewriteRecord(model="m"))

    pipeline = retriever.RetrievalPipeline("cross", "llm", Fixed(), scorer)
    pipeline.run("creator wording", ["a"])

    assert store.calls[0][0] == "policy wording"  # the search uses the rewrite
    assert scorer.seen is not None and scorer.seen[0] == "creator wording"


def test_rewrite_changes_only_the_search_text(store) -> None:
    class Fixed(Rewriter):
        def __call__(self, query, sources):
            return Rewrite("rewritten", RewriteRecord(model="m", tokens_in=7, cost_usd=0.001))

    pipeline = retriever.RetrievalPipeline(rewrite_mode="llm", rewriter=Fixed())

    chosen, result = pipeline.run("original", ["a"])

    assert store.calls == [("rewritten", 4, {"source": "a"})]
    assert len(chosen) == 4
    assert result.query == "original" and result.rewritten_query == "rewritten"
    assert result.rewrite is not None and result.rewrite.cost_usd == 0.001


def test_search_policy_emits_a_trace_only_inside_a_capture(store) -> None:
    retriever.search_policy("outside", ["a"])  # no sink: nothing is kept

    with trace.capture_searches() as traces:
        retriever.search_policy("inside", ["a", "b"])

    assert [t.query for t in traces] == ["inside"]
    assert traces[0].sources == ["a", "b"]
    assert [h.chunk_id for h in traces[0].hits] == ["a::0", "b::0", "a::1", "b::1"]


def test_capture_into_a_given_list_keeps_the_traces_when_the_block_raises(store) -> None:
    found: list = []

    with pytest.raises(RuntimeError), trace.capture_searches(found):
        retriever.search_policy("q", ["a"])
        raise RuntimeError("timeout")

    assert len(found) == 1


def test_select_takes_the_first_k_of_each_source_in_ranked_order() -> None:
    def candidate(source: str, n: int) -> retriever.Candidate:
        return retriever.Candidate(
            Document(page_content="", metadata={"source": source, "chunk_id": f"{source}{n}"}),
            1.0 - n / 10, 1.0 - n / 10)

    ranked = [candidate("a", 0), candidate("a", 1), candidate("b", 2), candidate("a", 3),
              candidate("b", 4)]

    chosen = retriever.select(ranked, ["a", "b"], 2)

    assert [c.doc.metadata["chunk_id"] for c in chosen] == ["a0", "a1", "b2", "b4"]
    assert retriever.select(ranked, None, 3) == ranked[:3]


def test_a_rewrite_cache_answers_without_a_call(tmp_path, monkeypatch) -> None:
    from music_rights_agent.rag import rewrite

    def boom():
        raise AssertionError("the model must not be called")

    monkeypatch.setattr(rewrite, "get_rewrite_llm", boom)
    cache = RewriteCache(tmp_path / "cache.json")
    cache.entries[RewriteCache.key("q", ["a"])] = CachedRewrite(
        text="cached", tokens_in=5, tokens_out=3, cost_usd=0.002)

    result = Rewriter(cache)("q", ["a"])

    assert result.text == "cached"
    assert result.record.cached is True and result.record.cost_usd == 0.002


def test_a_failed_rewrite_falls_back_to_the_query_and_is_not_cached(monkeypatch) -> None:
    from music_rights_agent.rag import rewrite

    class Broken:
        def invoke(self, messages):
            raise ConnectionError("down")

    monkeypatch.setattr(rewrite, "get_rewrite_llm", lambda: Broken())
    cache = RewriteCache(None)

    result = Rewriter(cache)("my query", ["a"])

    assert result.text == "my query"
    assert result.record.error is not None and "ConnectionError" in result.record.error
    assert cache.entries == {}


def test_a_rewrite_reads_the_answer_and_the_usage(monkeypatch) -> None:
    from langchain_core.messages import AIMessage

    from music_rights_agent.rag import rewrite

    message = AIMessage(
        content='"rewritten query"\nsecond line is ignored',
        response_metadata={"token_usage": {"prompt_tokens": 40, "completion_tokens": 9,
                                             "cost": 0.0003}},
    )

    class Fake:
        def invoke(self, messages):
            self.messages = messages
            return message

    fake = Fake()
    monkeypatch.setattr(rewrite, "get_rewrite_llm", lambda: fake)

    result = Rewriter()("q", ["a", "b"])

    assert result.text == "rewritten query"
    assert (result.record.tokens_in, result.record.tokens_out) == (40, 9)
    assert result.record.cost_usd == 0.0003
    assert "a, b" in fake.messages[1].content  # the sources are the only context it gets


def test_the_rewrite_cache_is_only_valid_for_its_model_and_prompt(tmp_path) -> None:
    path = tmp_path / "cache.json"
    cache = RewriteCache(path)
    cache.entries["k"] = CachedRewrite(text="t")
    cache.save()
    assert RewriteCache(path).entries.keys() == {"k"}

    text = path.read_text().replace('"prompt_sha256": "', '"prompt_sha256": "x')
    path.write_text(text)

    assert RewriteCache(path).entries == {}
