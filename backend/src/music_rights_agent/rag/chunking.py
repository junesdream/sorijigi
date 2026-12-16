"""Chunkers of the retrieval experiment: the same policy text, cut in other ways.

The baseline (one chunk per "##" section) stays in `ingest.py`. The three variants here cut the
RAW markdown (the baseline's chunk text has lost its blank lines) and keep the labels valid: every
chunk carries `file`, the parent "##" heading as `section` (the section it overlaps most),
`sections_touched` (all of them), `boundary` (it crosses a section boundary), `start_index` and
`chunk_id` (`<stem>::<n>`). Text before the first "##" belongs to no section and is dropped, like
in the baseline.

  overlap   fixed size with overlap over the whole document, headings are plain text.
  heading   the "##" sections; a section above HEADING_MAX_CHARS is split at "###" headings and
            blank lines, and every part but the first repeats the section heading.
  semantic  LangChain's SemanticChunker over the whole document (optional extra chunk-semantic).
"""

import logging
import re
import statistics
from dataclasses import dataclass
from pathlib import Path

import frontmatter
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from music_rights_agent.rag import constants as c

logger = logging.getLogger(__name__)

_H2 = re.compile(r"(?m)^## +(.+?)\s*$")
_UNIT_BREAK = re.compile(r"\n\s*\n|\n(?=### )")


@dataclass(frozen=True)
class SectionSpan:
    title: str
    start: int
    end: int


@dataclass(frozen=True)
class Piece:
    text: str  # what is indexed
    start: int  # where it lies in the document body (the span used to find its section)
    end: int


@dataclass
class ChunkedCorpus:
    documents: list[Document]
    dropped_without_section: int  # pieces that lie before the first "##"


def metadata_value(value: object) -> str | int | float | bool:
    """Chroma only stores primitive metadata values (dates become ISO strings)."""
    if isinstance(value, str | int | float | bool):
        return value
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def chunking_signature(chunking: str) -> str:
    """The settings of a chunker as text, part of the index hash. Empty for the baseline, so the
    hash (and the live index) of `section` does not change."""
    if chunking == "section":
        return ""
    if chunking == "overlap":
        return f"overlap:{c.OVERLAP_CHARS}/{c.OVERLAP_STEP_BACK}"
    if chunking == "heading":
        return f"heading:{c.HEADING_MAX_CHARS}"
    if chunking == "semantic":
        return f"semantic:percentile{c.SEMANTIC_PERCENTILE}/min{c.SEMANTIC_MIN_CHUNK_CHARS}"
    raise ValueError(f"unknown chunking {chunking!r}")


# --- finding a chunk in the document ---------------------------------------------------------


def section_spans(body: str) -> list[SectionSpan]:
    """The "##" sections of a document body, in order."""
    found = list(_H2.finditer(body))
    return [
        SectionSpan(m.group(1).strip(), m.start(), found[i + 1].start() if i + 1 < len(found)
                    else len(body))
        for i, m in enumerate(found)
    ]


def _squash(text: str) -> tuple[str, list[int]]:
    """Whitespace runs become one space, leading whitespace goes; also the original offset of
    every kept character."""
    kept: list[str] = []
    offsets: list[int] = []
    for i, char in enumerate(text):
        if char.isspace():
            if not kept or kept[-1] == " ":
                continue
            char = " "
        kept.append(char)
        offsets.append(i)
    return "".join(kept), offsets


def locate(body: str, chunks: list[str]) -> list[tuple[int, int]]:
    """(start, end) of every chunk in `body`, for chunks in document order. Tolerates changed
    whitespace (the semantic chunker joins sentences with a space)."""
    squashed, offsets = _squash(body)
    cursor = 0
    spans: list[tuple[int, int]] = []
    for chunk in chunks:
        needle = _squash(chunk)[0].strip()
        if not needle:
            raise ValueError("an empty chunk cannot be located")
        position = squashed.find(needle, cursor)
        if position < 0:
            position = squashed.find(needle)  # out of order (should not happen): search again
        if position < 0:
            raise ValueError(f"chunk not found in the document: {needle[:60]!r}")
        spans.append((offsets[position], offsets[position + len(needle) - 1] + 1))
        cursor = position + 1
    return spans


def assign_section(
    spans: list[SectionSpan], start: int, end: int
) -> tuple[str | None, list[str]]:
    """The section that a piece overlaps most (the first one on a tie) and all it touches."""
    overlaps = [(min(end, s.end) - max(start, s.start), s.title) for s in spans]
    touched = [(size, title) for size, title in overlaps if size > 0]
    if not touched:
        return None, []
    main = max(touched, key=lambda item: item[0])[1]  # max keeps the first of equal sizes
    return main, [title for _, title in touched]


# --- the three cuts --------------------------------------------------------------------------


def overlap_pieces(body: str) -> list[Piece]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=c.OVERLAP_CHARS, chunk_overlap=c.OVERLAP_STEP_BACK
    )
    texts = splitter.split_text(body)
    return [Piece(t, s, e) for t, (s, e) in zip(texts, locate(body, texts), strict=True)]


def split_section(body: str, span: SectionSpan, cap: int) -> list[Piece]:
    """One section as pieces of at most `cap` characters. The heading stays with the first block;
    every later part repeats it. A single block above `cap` stays whole."""
    text = body[span.start:span.end]
    if len(text.strip()) <= cap:
        return [Piece(text.strip(), span.start, span.start + len(text.rstrip()))]
    heading, _, _ = text.partition("\n")
    heading = heading.strip()
    units: list[tuple[int, int]] = []  # offsets in `text`, the heading line not included
    cursor = len(heading) + 1
    for found in [*_UNIT_BREAK.finditer(text, cursor), None]:
        end = found.start() if found else len(text)
        if text[cursor:end].strip():
            units.append((cursor, end))
        cursor = found.end() if found else len(text)
    pieces: list[Piece] = []
    group: list[tuple[int, int]] = []

    def flush() -> None:
        if not group:
            return
        start = 0 if not pieces else group[0][0]  # the first part starts at the heading
        end = group[-1][1]
        content = text[start:end].strip()
        if pieces:
            content = f"{heading}\n\n{content}"
        pieces.append(Piece(content, span.start + start, span.start + end))
        group.clear()

    for unit in units:
        first_start = 0 if not pieces else (group[0][0] if group else unit[0])
        if group and unit[1] - first_start > cap:
            flush()
        group.append(unit)
    flush()
    return pieces


def heading_pieces(body: str) -> list[Piece]:
    cap = c.HEADING_MAX_CHARS
    return [p for span in section_spans(body) for p in split_section(body, span, cap)]


def semantic_pieces(body: str, embeddings: Embeddings) -> list[Piece]:
    try:
        from langchain_experimental.text_splitter import SemanticChunker
    except ImportError as exc:
        raise RuntimeError(
            "CHUNKING=semantic needs the optional extra: uv sync --extra chunk-semantic"
        ) from exc
    splitter = SemanticChunker(
        embeddings,
        breakpoint_threshold_type="percentile",
        breakpoint_threshold_amount=c.SEMANTIC_PERCENTILE,
        min_chunk_size=c.SEMANTIC_MIN_CHUNK_CHARS,
    )
    texts = splitter.split_text(body)
    return [Piece(t, s, e) for t, (s, e) in zip(texts, locate(body, texts), strict=True)]


# --- the corpus ------------------------------------------------------------------------------


def chunk_policies(
    policies_dir: Path, chunking: str, embeddings: Embeddings | None = None
) -> ChunkedCorpus:
    """Every policy snapshot cut as `chunking` says (overlap, heading or semantic)."""
    if chunking == "semantic" and embeddings is None:
        raise ValueError("semantic chunking needs the embedding model")
    documents: list[Document] = []
    dropped = 0
    for path in sorted(policies_dir.glob("*.md")):
        post = frontmatter.load(path)
        body = post.content
        base = {key: metadata_value(value) for key, value in post.metadata.items()}
        if chunking == "overlap":
            pieces = overlap_pieces(body)
        elif chunking == "heading":
            pieces = heading_pieces(body)
        elif chunking == "semantic":
            pieces = semantic_pieces(body, embeddings)  # type: ignore[arg-type]
        else:
            raise ValueError(f"not a variant chunking: {chunking!r}")
        spans = section_spans(body)
        n = 0
        for piece in pieces:
            main, touched = assign_section(spans, piece.start, piece.end)
            if main is None:
                dropped += 1
                continue
            metadata = {
                **base,
                "file": path.name,
                "section": main,
                "sections_touched": " | ".join(touched),
                "boundary": len(touched) > 1,
                "start_index": piece.start,
                "chunking": chunking,
                "chunk_id": f"{path.stem}::{n}",
            }
            documents.append(Document(page_content=piece.text, metadata=metadata))
            n += 1
    if dropped:
        logger.info("chunking %s: %d piece(s) before the first section dropped", chunking, dropped)
    return ChunkedCorpus(documents, dropped)


def chunk_stats(
    documents: list[Document], all_sections: set[tuple[str, str]] | None = None
) -> dict[str, float | int]:
    """Size of the chunks in characters, the share that crosses a section boundary and, given the
    (file, section) pairs of the baseline, how many sections are the main section of a chunk (a
    section that is not can never be a section hit)."""
    sizes = sorted(len(d.page_content) for d in documents)
    if not sizes:
        return {"count": 0}
    crossing = sum(1 for d in documents if d.metadata.get("boundary"))
    covered = {(d.metadata["file"], d.metadata["section"]) for d in documents}
    extra = {}
    if all_sections:
        extra = {
            "sections_total": len(all_sections),
            "sections_with_main_chunk": len(covered & all_sections),
        }
    return {
        "count": len(sizes),
        "chars_min": sizes[0],
        "chars_median": statistics.median(sizes),
        "chars_p90": sizes[min(len(sizes) - 1, int(0.9 * len(sizes)))],
        "chars_max": sizes[-1],
        "boundary_share": round(crossing / len(sizes), 4),
        **extra,
    }
