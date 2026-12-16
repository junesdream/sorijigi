"""The chunkers of the retrieval experiment (rag/chunking.py): offsets, sections, labels."""

from pathlib import Path

import frontmatter
import pytest

from music_rights_agent.rag import chunking as ch
from music_rights_agent.rag import constants as c
from music_rights_agent.rag.ingest import load_chunks

POLICIES_DIR = Path(__file__).resolve().parents[1] / "data" / "policies"
BODY = (
    "Preamble text before any section.\n\n"
    "## First\n\nAlpha one. Alpha two.\n\n### Detail\n\nDetail text here.\n\n"
    "## Second\n\nBeta one.\n\nBeta two.\n"
)


def test_section_spans_find_every_h2_heading() -> None:
    spans = ch.section_spans(BODY)

    assert [s.title for s in spans] == ["First", "Second"]
    assert BODY[spans[0].start:spans[0].end].startswith("## First")
    assert spans[0].end == spans[1].start
    assert spans[1].end == len(BODY)


def test_h3_headings_are_not_sections() -> None:
    assert "Detail" not in [s.title for s in ch.section_spans(BODY)]


def test_locate_finds_chunks_despite_changed_whitespace() -> None:
    spans = ch.locate("a  b\n\nc d e", ["a b", "c d e"])

    assert spans == [(0, 4), (6, 11)]


def test_locate_rejects_text_that_is_not_in_the_document() -> None:
    with pytest.raises(ValueError, match="not found"):
        ch.locate("some text", ["other text"])


def test_assign_section_takes_the_largest_overlap_and_lists_all() -> None:
    spans = [ch.SectionSpan("A", 0, 100), ch.SectionSpan("B", 100, 200)]

    assert ch.assign_section(spans, 10, 60) == ("A", ["A"])
    assert ch.assign_section(spans, 80, 160) == ("B", ["A", "B"])
    assert ch.assign_section(spans, 90, 110) == ("A", ["A", "B"])  # a tie: the first one


def test_assign_section_of_a_preamble_is_none() -> None:
    spans = [ch.SectionSpan("A", 50, 100)]

    assert ch.assign_section(spans, 0, 40) == (None, [])


def test_a_short_section_is_one_piece_with_its_heading() -> None:
    span = ch.section_spans(BODY)[1]

    pieces = ch.split_section(BODY, span, 1000)

    assert [p.text for p in pieces] == ["## Second\n\nBeta one.\n\nBeta two."]


def test_a_long_section_splits_and_repeats_the_heading() -> None:
    body = "## Long\n\n" + "\n\n".join(f"Paragraph {i} " + "x" * 80 for i in range(6))
    span = ch.section_spans(body)[0]

    pieces = ch.split_section(body, span, 200)

    assert len(pieces) > 1
    assert all(p.text.startswith("## Long\n\n") for p in pieces)
    assert all(len(p.text) <= 200 + len("## Long\n\n") for p in pieces)
    joined = " ".join(p.text for p in pieces)
    assert all(f"Paragraph {i} " in joined for i in range(6))  # nothing is lost
    starts = [p.start for p in pieces]
    assert starts == sorted(starts)


def test_a_block_above_the_cap_stays_whole() -> None:
    body = "## Big\n\n" + "y" * 500
    span = ch.section_spans(body)[0]

    pieces = ch.split_section(body, span, 100)

    assert len(pieces) == 1
    assert "y" * 500 in pieces[0].text


def test_overlap_pieces_are_located_and_overlap() -> None:
    body = "## S\n\n" + " ".join(f"word{i}" for i in range(400))

    pieces = ch.overlap_pieces(body)

    assert len(pieces) > 1
    assert all(len(p.text) <= c.OVERLAP_CHARS for p in pieces)
    assert pieces[2].start < pieces[1].end  # the step back (piece 0 is the heading alone)
    assert all(body[p.start:p.end] == p.text for p in pieces)


def test_signature_is_empty_for_the_baseline_only() -> None:
    assert ch.chunking_signature("section") == ""
    signatures = {ch.chunking_signature(name) for name in ("overlap", "heading", "semantic")}
    assert len(signatures) == 3
    assert "" not in signatures
    with pytest.raises(ValueError):
        ch.chunking_signature("nonsense")


def test_the_baseline_chunking_is_not_a_variant() -> None:
    with pytest.raises(ValueError, match="not a variant"):
        ch.chunk_policies(POLICIES_DIR, "section")


def test_semantic_chunking_needs_the_embedding_model() -> None:
    with pytest.raises(ValueError, match="embedding"):
        ch.chunk_policies(POLICIES_DIR, "semantic")


@pytest.mark.parametrize("name", ["overlap", "heading"])
def test_variant_chunks_keep_the_labels_valid(name: str) -> None:
    baseline = load_chunks(POLICIES_DIR)
    sections = {(b.metadata["file"], b.metadata["section"]) for b in baseline}

    corpus = ch.chunk_policies(POLICIES_DIR, name)

    ids = [d.metadata["chunk_id"] for d in corpus.documents]
    assert len(ids) == len(set(ids))
    for doc in corpus.documents:
        meta = doc.metadata
        assert (meta["file"], meta["section"]) in sections  # a section of the baseline
        assert meta["chunking"] == name
        assert meta["source"] and meta["url"]  # the front matter is kept
        assert meta["section"] in meta["sections_touched"].split(" | ")
    files = {p.name for p in POLICIES_DIR.glob("*.md")}
    assert {d.metadata["file"] for d in corpus.documents} == files


def test_heading_chunking_covers_every_section_and_never_crosses_one() -> None:
    baseline = load_chunks(POLICIES_DIR)
    corpus = ch.chunk_policies(POLICIES_DIR, "heading")

    covered = {(d.metadata["file"], d.metadata["section"]) for d in corpus.documents}
    assert covered == {(b.metadata["file"], b.metadata["section"]) for b in baseline}
    assert not any(d.metadata["boundary"] for d in corpus.documents)


def test_heading_chunks_start_with_their_section_heading() -> None:
    for doc in ch.chunk_policies(POLICIES_DIR, "heading").documents:
        assert doc.page_content.startswith("## ")


def test_chunk_texts_come_from_the_policy_file() -> None:
    path = next(POLICIES_DIR.glob("suno_terms.md"))
    body = " ".join(frontmatter.load(path).content.split())

    for doc in ch.chunk_policies(POLICIES_DIR, "overlap").documents:
        if doc.metadata["file"] == path.name:
            assert " ".join(doc.page_content.split()) in body


def test_chunk_stats_report_size_and_boundary_share() -> None:
    docs = ch.chunk_policies(POLICIES_DIR, "overlap").documents

    stats = ch.chunk_stats(docs, {(d.metadata["file"], d.metadata["section"]) for d in docs})

    assert stats["count"] == len(docs)
    assert stats["chars_max"] <= c.OVERLAP_CHARS
    assert 0 < stats["boundary_share"] < 1
    assert stats["sections_with_main_chunk"] == stats["sections_total"]
    assert ch.chunk_stats([]) == {"count": 0}
