"""retrieval_mode=fixed, retrieval side: setting, queries, chunks in the prompt, search events.

No API calls. The model call and the eval output are in test_fixed_search_agent.py.
"""

import pytest
from fixed_search_helpers import EMAIL, doc, make_track
from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableLambda
from pydantic import ValidationError

from music_rights_agent.config import Settings
from music_rights_agent.graph import fixed_search
from music_rights_agent.graph.prompts import CHECK_SYSTEM_PROMPT, FIXED_SYSTEM_PROMPT

# --- setting -------------------------------------------------------------------------------


def test_the_default_is_agent_retrieval() -> None:
    assert Settings(_env_file=None).retrieval_mode == "agent"


def test_retrieval_mode_comes_from_the_environment(monkeypatch) -> None:
    monkeypatch.setenv("RETRIEVAL_MODE", "fixed")
    assert Settings(_env_file=None).retrieval_mode == "fixed"


def test_an_unknown_retrieval_mode_is_rejected(monkeypatch) -> None:
    monkeypatch.setenv("RETRIEVAL_MODE", "hybrid")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


# --- queries and retrieval -----------------------------------------------------------------


def test_every_check_has_two_fixed_queries_license_its_own() -> None:
    assert len(fixed_search.queries_for("spotify")) == 2
    assert fixed_search.queries_for("youtube_channel") == fixed_search.PLATFORM_QUERIES
    assert fixed_search.queries_for("license") == fixed_search.LICENSE_QUERIES
    assert fixed_search.PLATFORM_QUERIES != fixed_search.LICENSE_QUERIES


async def test_both_queries_run_with_the_source_filter_and_the_default_k(searches) -> None:
    sources = ["youtube_music", "youtube_cid"]
    result = await fixed_search.search("youtube_music_cid", sources)
    assert [q for q, _ in result] == list(fixed_search.PLATFORM_QUERIES)
    assert sorted(c[0] for c in searches.calls) == sorted(fixed_search.PLATFORM_QUERIES)
    assert all(c[1] == sources and not c[2] and not c[3] for c in searches.calls)  # k not set


def test_policy_text_has_the_chunk_fields_and_one_section_per_search() -> None:
    first = [(doc("a::1", f"Write to {EMAIL} today."), 0.91)]
    text = fixed_search.policy_text([("q one", first), ("q two", [])])
    assert "## Search 1: q one" in text and "## Search 2: q two" in text
    assert "chunk_id: a::1" in text and "file: a::1.md" in text and "url: https://x/a::1" in text
    assert "relevance: 0.91" in text and EMAIL in text
    assert "No matching policy text found." in text


def test_a_chunk_is_not_repeated_in_the_second_search() -> None:
    both = [(doc("a::1"), 0.9), (doc("b::2"), 0.8)]
    second = [(doc("a::1"), 0.7), (doc("c::3"), 0.6)]
    text = fixed_search.policy_text([("q1", both), ("q2", second)])
    assert text.count("chunk_id: a::1") == 1
    assert "chunk_id: b::2" in text and "chunk_id: c::3" in text
    again = fixed_search.policy_text([("q1", both), ("q2", both)])
    assert "Nothing new" in again and again.count("chunk_id: a::1") == 1


async def test_messages_have_the_policy_text_first_and_the_track_last(searches) -> None:
    messages = await fixed_search.build_messages("spotify", ["spotify"], make_track("my note"))
    assert all(isinstance(m, HumanMessage) for m in messages) and len(messages) == 2
    assert "chunk_id: a::1" in messages[0].content
    assert "<track>" in messages[1].content and "my note" in messages[1].content


class Collector(AsyncCallbackHandler):
    def __init__(self) -> None:
        self.events: list[tuple] = []

    async def on_custom_event(self, name, data, *, run_id, metadata=None, **kwargs):
        self.events.append((name, data))


async def test_the_searches_are_reported_as_events_inside_a_run(searches) -> None:
    collector = Collector()

    async def build(_):
        return await fixed_search.build_messages("spotify", ["spotify"], make_track())

    await RunnableLambda(build).ainvoke(None, {"callbacks": [collector]})
    assert [e[0] for e in collector.events] == ["fixed_search", "fixed_search"]
    assert collector.events[0][1] == {
        "query": fixed_search.PLATFORM_QUERIES[0], "chunks": ["a::1.md::Rules (0.90)"],
    }


async def test_building_messages_outside_a_run_works_without_events(searches) -> None:
    assert await fixed_search.build_messages("spotify", ["spotify"], make_track())


# --- prompt --------------------------------------------------------------------------------


def test_the_fixed_prompt_differs_from_the_agent_prompt_only_in_two_places() -> None:
    agent_lines, fixed_lines = CHECK_SYSTEM_PROMPT.split("\n"), FIXED_SYSTEM_PROMPT.split("\n")
    assert len(agent_lines) == len(fixed_lines)
    changed = [(a, f) for a, f in zip(agent_lines, fixed_lines, strict=True) if a != f]
    assert len(changed) == 2
    assert "search_policy" in CHECK_SYSTEM_PROMPT and "search_policy" not in FIXED_SYSTEM_PROMPT
    assert "two fixed searches" in changed[0][1]
