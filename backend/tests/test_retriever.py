"""Per-source retrieval with a fake store (no embeddings, no Chroma)."""

from langchain_core.documents import Document

from music_rights_agent.rag import retriever


class FakeStore:
    """Returns k docs for the filtered source; one source scores much higher than the rest."""

    SCORES = {"youtube_cid": 0.9, "youtube_music": 0.5, "distributor": 0.4}

    def __init__(self) -> None:
        self.calls: list[tuple[int, dict]] = []

    def similarity_search_with_relevance_scores(self, query, k, filter):
        self.calls.append((k, filter))
        source = filter["source"]
        return [
            (Document(page_content=f"{source} {i}", metadata={"source": source}),
             self.SCORES[source] - i * 0.01)
            for i in range(k)
        ]


def use_fake_store(monkeypatch) -> FakeStore:
    store = FakeStore()
    monkeypatch.setattr(retriever, "get_store", lambda: store)
    return store


def test_multi_source_searches_each_source_separately(monkeypatch):
    store = use_fake_store(monkeypatch)
    sources = ["youtube_music", "youtube_cid", "distributor"]
    results = retriever.search_policy("q", sources)
    assert store.calls == [(2, {"source": s}) for s in sources]
    # Every source is represented even though youtube_cid scores highest everywhere.
    assert sorted(doc.metadata["source"] for doc, _ in results) == sorted(sources * 2)
    scores = [score for _, score in results]
    assert scores == sorted(scores, reverse=True)


def test_single_source_unchanged_k(monkeypatch):
    store = use_fake_store(monkeypatch)
    results = retriever.search_policy("q", ["youtube_cid"])
    assert store.calls == [(4, {"source": "youtube_cid"})]
    assert len(results) == 4


def test_explicit_k_is_per_source(monkeypatch):
    store = use_fake_store(monkeypatch)
    retriever.search_policy("q", ["youtube_music", "distributor"], k=3)
    assert [k for k, _ in store.calls] == [3, 3]
