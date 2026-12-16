"""Text-level section hit (descriptive, not part of the gate): does a top-3 chunk *contain* the
expected section, not only carry its label?

A chunk has one parent `section` label (the section it overlaps most) and `sections_touched`
(all sections whose text it holds, joined by " | "). The label-based hit of the plan (file +
section hit@3) is the right measure for the baseline, where one chunk is one section. A chunker
that merges sections puts the text of a section into a chunk that carries another label; the
label-based hit then calls it a miss although the model would read the text. This module counts
both, so a drop that is only a labelling effect can be told from one that is not.
Pure functions over the stored traces and the chunk metadata; no index build, no model.
"""

SEPARATOR = " | "


def touched_sections(metadata: dict) -> set[str]:
    """The sections whose text a chunk holds (the label itself when nothing else is stored)."""
    stored = metadata.get("sections_touched") or ""
    sections = {part for part in stored.split(SEPARATOR) if part}
    return sections or {metadata["section"]}


def text_hit(chunks: list[dict], expected_file: str, expected_sections: set[str]) -> bool:
    """True if one of `chunks` (metadata dicts, in rank order) is of the expected file and holds
    the text of one of the expected sections."""
    return any(c["file"] == expected_file and touched_sections(c) & expected_sections
               for c in chunks)


def label_hit(chunks: list[dict], expected_file: str, expected_sections: set[str]) -> bool:
    """The strict reading: the chunk's own label is an expected section."""
    return any(c["file"] == expected_file and c["section"] in expected_sections for c in chunks)
