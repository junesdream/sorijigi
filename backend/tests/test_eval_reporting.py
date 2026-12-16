"""--verbose helpers of evals/search_calls.py: search queries and returned chunks (no API calls)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "evals"))

from search_calls import SearchCall, parse_chunks, query_of  # noqa: E402

TOOL_OUTPUT = (
    "chunk_id: a::1\nfile: youtube_altered_content.md\nurl: http://x\n"
    "section: Risks of not disclosing\nrelevance: 0.62\ntext:\nCreators who ...\n\n---\n\n"
    "chunk_id: b::0\nfile: youtube_ai_labels_blog.md\nurl: http://y\n"
    "section: Our commitment to responsibility\nrelevance: 0.58\ntext:\nA label alone ..."
)


def test_parse_chunks_gives_file_section_and_relevance_in_order() -> None:
    assert parse_chunks(TOOL_OUTPUT) == [
        "youtube_altered_content.md::Risks of not disclosing (0.62)",
        "youtube_ai_labels_blog.md::Our commitment to responsibility (0.58)",
    ]


def test_parse_chunks_of_the_no_result_message_is_empty() -> None:
    assert parse_chunks("No matching policy text found.") == []


def test_a_chunk_text_that_looks_like_a_field_is_not_taken_for_one() -> None:
    text = "file: a.md\nsection: S\nrelevance: 0.5\ntext:\nfile: not-this.md\n"

    assert parse_chunks(text) == ["a.md::S (0.5)"]


def test_query_of_reads_the_inputs_dict_or_the_dict_repr_or_plain_text() -> None:
    assert query_of("ignored", {"query": "from inputs"}) == "from inputs"
    assert query_of("{'query': \"it's a repr\"}") == "it's a repr"
    assert query_of("just text") == "just text"
    assert query_of("{'other': 1}") == "{'other': 1}"


def test_search_call_defaults_to_no_chunks() -> None:
    assert SearchCall("q").chunks == []
