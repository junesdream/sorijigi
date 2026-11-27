"""Per-source retrieval (vector and hybrid) with a fake store (no embeddings, no Chroma)."""

import pytest
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

from music_rights_agent.config import Settings
from music_rights_agent.rag import retriever


@pytest.fixture(autouse=True)
def vector_mode_by_default(monkeypatch):
    """The tests below do not depend on a RETRIEVAL_MODE in the developer's .env."""
    monkeypatch.setattr(retriever, "get_settings", lambda: Settings(_env_file=None))
    monkeypatch.delenv("RETRIEVAL_MODE", raising=False)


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


# ---- hybrid: BM25 + vector with rank fusion -------------------------------------------------

CHUNKS = {
    "youtube": [
        ("Disclose AI use", "Creators must disclose realistic AI content in the upload settings."),
        ("Labels", "A label appears below the video player for AI generated music."),
        ("Risks", "Creators who skip it risk suspension from the YouTube Partner Program."),
        ("Detection", "Systems may detect AI content automatically and add a label."),
    ],
    "spotify": [("Credits", "AI credits show which part of a track was generated.")],
}


def chunk_docs(source):
    return [
        Document(page_content=text, metadata={"source": source, "section": name})
        for name, text in CHUNKS[source]
    ]


class FixedVectorRetriever(BaseRetriever):
    """Returns the chunks of the filtered source in a fixed order (the 'vector ranking')."""

    docs: list[Document]
    k: int

    def _get_relevant_documents(self, query, *, run_manager):
        return self.docs[: self.k]


class FakeHybridStore:
    def __init__(self, vector_order: list[str]) -> None:
        self.vector_order = vector_order  # section names, best first
        self.retriever_args: list[dict] = []

    def get(self, where=None):
        docs = [d for s in CHUNKS if where is None or where["source"] == s for d in chunk_docs(s)]
        return {
            "documents": [d.page_content for d in docs], "metadatas": [d.metadata for d in docs]
        }

    def similarity_search_with_relevance_scores(self, query, k, filter):
        return [(chunk_docs(filter["source"])[0], 0.42)]  # the vector path, for the mode test

    def as_retriever(self, search_kwargs):
        self.retriever_args.append(search_kwargs)
        source = search_kwargs.get("filter", {}).get("source", "youtube")
        by_name = {d.metadata["section"]: d for d in chunk_docs(source)}
        ordered = [by_name[n] for n in self.vector_order if n in by_name]
        return FixedVectorRetriever(docs=ordered, k=search_kwargs["k"])


def use_hybrid_store(monkeypatch, vector_order) -> FakeHybridStore:
    store = FakeHybridStore(vector_order)
    monkeypatch.setattr(retriever, "get_store", lambda: store)
    monkeypatch.setattr(retriever, "_index_version", lambda: "v1")
    retriever._bm25.cache_clear()
    return store


def test_tokenize_lowercases_and_splits_on_non_word_characters():
    assert retriever.tokenize("Partner-Program, YouTube's Rules!") == [
        "partner", "program", "youtube", "s", "rules"
    ]


def test_hybrid_lifts_a_chunk_with_the_exact_words_that_the_vector_ranking_buried(monkeypatch):
    # The vector ranking puts "Risks" 4th, so a vector top 3 would miss it. BM25 puts it 1st
    # (only chunk with "Partner Program" and "suspension"); the fusion keeps it in the top 3.
    store = use_hybrid_store(monkeypatch, ["Disclose AI use", "Labels", "Detection", "Risks"])

    hits = retriever.search_policy("Partner Program suspension", ["youtube"], k=3, mode="hybrid")

    sections = [doc.metadata["section"] for doc, _ in hits]
    assert len(sections) == 3 and "Risks" in sections  # a vector top 3 would not have it
    assert store.retriever_args == [{"k": retriever.K_CANDIDATES, "filter": {"source": "youtube"}}]


def test_hybrid_scores_are_scaled_fusion_scores_sorted_best_first(monkeypatch):
    use_hybrid_store(monkeypatch, ["Risks", "Disclose AI use", "Labels", "Detection"])

    hits = retriever.search_policy("Partner Program suspension", ["youtube"], mode="hybrid")

    scores = [score for _, score in hits]
    assert scores == sorted(scores, reverse=True)
    assert scores[0] == pytest.approx(1.0)  # rank 1 in both rankings
    assert all(0 < s <= 1 for s in scores)
    assert all("relevance_score" not in doc.metadata for doc, _ in hits)


def test_hybrid_searches_each_source_with_its_own_filter_and_default_k(monkeypatch):
    store = use_hybrid_store(monkeypatch, ["Credits", "Risks", "Labels", "Detection"])

    hits = retriever.search_policy("AI credits", ["youtube", "spotify"], mode="hybrid")

    filters = [a["filter"] for a in store.retriever_args]
    assert filters == [{"source": "youtube"}, {"source": "spotify"}]
    sources = [doc.metadata["source"] for doc, _ in hits]
    assert sources.count("spotify") == 1 and sources.count("youtube") == 2  # k = 2 per source


def test_the_setting_selects_the_mode_and_an_explicit_mode_wins(monkeypatch):
    use_hybrid_store(monkeypatch, ["Risks", "Disclose AI use", "Labels", "Detection"])
    hybrid = Settings(_env_file=None, retrieval_mode="hybrid")
    monkeypatch.setattr(retriever, "get_settings", lambda: hybrid)

    from_setting = retriever.search_policy("Partner Program", ["youtube"])
    explicit_vector = retriever.search_policy("Partner Program", ["youtube"], mode="vector")

    assert from_setting[0][1] == pytest.approx(1.0)  # a fusion score
    assert explicit_vector == [(chunk_docs("youtube")[0], 0.42)]  # the vector path


def test_retrieval_mode_defaults_to_vector_and_rejects_other_values():
    assert Settings.model_fields["retrieval_mode"].default == "vector"
    with pytest.raises(ValueError):
        Settings(_env_file=None, retrieval_mode="bm25")


def test_the_bm25_index_is_cached_per_source_and_index_version(monkeypatch):
    use_hybrid_store(monkeypatch, ["Risks", "Disclose AI use", "Labels", "Detection"])

    first = retriever._bm25("youtube", "v1")

    assert retriever._bm25("youtube", "v1") is first
    assert retriever._bm25("youtube", "v2") is not first  # the index was rebuilt
    assert retriever._bm25("spotify", "v1") is not first
