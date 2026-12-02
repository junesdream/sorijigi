"""Compares the live page with a snapshot, passage by passage (difflib). No model, no judgement.

A snapshot holds excerpts of a page ("[…]" marks the gaps), so the page has far more text than
the snapshot. The comparison therefore runs from the snapshot: for every passage (a line of a
"##" section) it looks for the same text on the page. Text that is only on the page is not
reported, because it cannot be told from the parts the excerpt left out.

- found word for word (case, punctuation and Markdown marks ignored): unchanged, not reported
- a similar passage on the page: "changed", with a word diff (any other word counts: a single
  "must" that became "may" is a change, and the model decides whether it matters)
- nothing similar: "removed" (it may also have moved or been rewritten beyond recognition)
- too little of the snapshot found at all: the page is "not comparable" (another page,
  rendered by JavaScript, blocked or rewritten); that is not a change to judge.
"""

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

from music_rights_agent.schemas.policy_watch import SectionChange

MIN_BLOCK_CHARS = 25  # shorter lines (menu items, labels) say too little to match
FOUND_RATIO = 0.55  # at or above: the same passage on the page, edited
MIN_FOUND_SHARE = 0.3  # below this share of passages found, the page is not comparable
CANDIDATES = 3  # page lines tried per passage (best word overlap first)
MAX_CHANGES = 25  # kept per snapshot; the rest is counted
MAX_TEXT_CHARS = 1200
KEEP_WORDS = 6  # unchanged words kept around a change in a word diff

_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_LEADING = re.compile(r"^\s*(?:[>*+-]\s+|\d+[.)]\s+)+")
_OMITTED = re.compile(r"\[\s*(?:…|\.\.\.)\s*\]")  # the gap marker of an excerpt
_WORD = re.compile(r"\w+")
_QUOTES = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-"})


@dataclass(frozen=True)
class Passage:
    section: str
    text: str  # cleaned (no Markdown marks), case kept: what a person reads
    norm: str  # for matching: the words, lower case, without punctuation
    words: frozenset[str]


@dataclass(frozen=True)
class Comparison:
    found_share: float  # passages found on the page (as is or changed), 0 to 1
    changes: list[SectionChange]  # at most MAX_CHANGES
    omitted: int  # differences beyond MAX_CHANGES


def clean(line: str) -> str:
    """The text of a Markdown line: links, images, emphasis, list marks and table bars removed."""
    line = _LINK.sub(r"\1", _IMAGE.sub("", line))
    line = _LEADING.sub("", line).replace("|", " ")
    line = line.replace("**", "").replace("__", "").replace("`", "")
    return " ".join(unicodedata.normalize("NFKC", line).split())


def _normalize(text: str) -> str:
    return " ".join(_WORD.findall(text.translate(_QUOTES).casefold()))


def passages(markdown: str, only_sections: bool, min_chars: int = MIN_BLOCK_CHARS) -> list[Passage]:
    """The passages (lines of at least `min_chars` characters) of a Markdown text. With
    `only_sections`, only text below a "##" heading counts, like the index (rag/ingest.py) does
    for a snapshot."""
    result: list[Passage] = []
    section = None if only_sections else ""
    for raw in markdown.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            section = clean(line[3:]) if only_sections else ""
            continue
        if not line or line.startswith("#") or set(line) <= set("|-: "):
            continue
        for piece in _OMITTED.split(line):  # a gap marker inside a line splits it
            text = clean(piece)
            norm = _normalize(text)
            if section is None or len(text) < min_chars or not norm:
                continue
            result.append(Passage(section, text, norm, frozenset(norm.split())))
    return result


def _closest(passage: Passage, page: list[Passage]) -> tuple[float, Passage | None]:
    """The page passage most like `passage` (ratio 0 to 1): word overlap picks a few candidates,
    difflib measures them."""
    def overlap(other: Passage) -> float:
        return len(passage.words & other.words) / len(passage.words | other.words)

    ranked = sorted(page, key=overlap, reverse=True)[:CANDIDATES]
    best: tuple[float, Passage | None] = (0.0, None)
    for other in ranked:
        if not passage.words & other.words:
            break
        ratio = SequenceMatcher(None, passage.norm, other.norm, autojunk=False).ratio()
        if ratio > best[0]:
            best = (ratio, other)
    return best


def word_diff(before: str, after: str) -> str:
    """[-removed words-] {+added words+}; long unchanged runs are shortened with "…"."""
    old, new = before.split(), after.split()
    parts: list[str] = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == "equal":
            words = old[i1:i2]
            if len(words) > 2 * KEEP_WORDS:
                first = i1 == 0
                last = i2 == len(old)
                head = [] if first else words[:KEEP_WORDS]
                tail = [] if last else words[-KEEP_WORDS:]
                words = [*head, "…", *tail]
            parts.append(" ".join(words))
            continue
        if i2 > i1:
            parts.append("[-" + " ".join(old[i1:i2]) + "-]")
        if j2 > j1:
            parts.append("{+" + " ".join(new[j1:j2]) + "+}")
    return " ".join(parts)


def _short(text: str) -> str:
    return text if len(text) <= MAX_TEXT_CHARS else text[: MAX_TEXT_CHARS - 1].rstrip() + "…"


def compare(snapshot_md: str, page_md: str) -> Comparison:
    """How the live page differs from the snapshot (a snapshot without passages: found 0)."""
    wanted = passages(snapshot_md, only_sections=True)
    # Every line of the page, short ones too: a passage may be wrapped over several lines.
    page_text = " ".join(p.norm for p in passages(page_md, only_sections=False, min_chars=0))
    page = passages(page_md, only_sections=False)  # the lines a passage is matched against
    found = 0
    changes: list[SectionChange] = []
    for passage in wanted:
        if passage.norm in page_text:
            found += 1
            continue
        ratio, match = _closest(passage, page)
        if ratio >= FOUND_RATIO and match is not None:
            found += 1
            changes.append(SectionChange(
                section=passage.section, kind="changed", before=_short(passage.text),
                after=_short(match.text), diff=_short(word_diff(passage.text, match.text)),
            ))
        else:
            changes.append(SectionChange(
                section=passage.section, kind="removed", before=_short(passage.text),
                diff=_short("[-" + passage.text + "-]"),
            ))
    share = found / len(wanted) if wanted else 0.0
    return Comparison(share, changes[:MAX_CHANGES], max(len(changes) - MAX_CHANGES, 0))
