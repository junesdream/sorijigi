"""evals/search_log.py: which check made which search, and the log file."""

from search_log import check_of_sources, entries_of, write_search_log

from music_rights_agent.graph.nodes.platform import PLATFORM_SOURCES
from music_rights_agent.schemas.experiment import SearchLog
from music_rights_agent.schemas.retrieval import Hit, SearchTrace


def trace(sources: list[str] | None, chunk_ids: tuple[str, ...] = ("a::0",)) -> SearchTrace:
    hits = [Hit(chunk_id=i, file="a.md", section="S", source="a", score=0.5, vector_score=0.5,
                chars=10) for i in chunk_ids]
    return SearchTrace(query="q", sources=sources, chunking="section", depth=2, k_final=2,
                       hits=hits)


def test_every_platform_node_is_recognised_by_its_sources() -> None:
    for platform, sources in PLATFORM_SOURCES.items():
        assert check_of_sources(sources) == platform.value


def test_the_license_node_searches_one_tool_source() -> None:
    assert check_of_sources(["suno"]) == "license"
    assert check_of_sources(["udio"]) == "license"


def test_unknown_sources_are_marked_not_guessed() -> None:
    assert check_of_sources(["suno", "udio"]) == "unknown"
    assert check_of_sources(["nope"]) == "unknown"
    assert check_of_sources(None) == "unknown"
    assert check_of_sources([]) == "unknown"


def test_entries_keep_the_order_and_the_one_based_run() -> None:
    entries = entries_of("case1", 2, [trace(["suno"]), trace(["spotify"])])

    assert [(e.case_id, e.run, e.check) for e in entries] == [
        ("case1", 2, "license"), ("case1", 2, "spotify")]


def test_the_log_is_written_and_read_back(tmp_path) -> None:
    path = tmp_path / "sub" / "log.json"
    entries = entries_of("c", 1, [trace(["deezer"], ("deezer::3", "deezer::4"))])

    write_search_log(path, "rerank", "section", entries)

    log = SearchLog.model_validate_json(path.read_text())
    assert (log.variant, log.chunking) == ("rerank", "section")
    assert [h.chunk_id for h in log.searches[0].trace.hits] == ["deezer::3", "deezer::4"]
