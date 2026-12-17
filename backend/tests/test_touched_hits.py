"""evals/touched_hits.py: the text-level section hit next to the label-based one."""

import touched_hits as th


def chunk(section: str, touched: str | None = None, file: str = "a.md") -> dict:
    meta = {"file": file, "section": section}
    if touched is not None:
        meta["sections_touched"] = touched
    return meta


def test_a_merged_chunk_holds_the_text_of_a_section_it_does_not_carry_the_label_of() -> None:
    merged = chunk("Big", "Big | Small")

    assert th.text_hit([merged], "a.md", {"Small"}) is True
    assert th.label_hit([merged], "a.md", {"Small"}) is False


def test_a_chunk_without_stored_sections_counts_for_its_own_label_only() -> None:
    assert th.touched_sections(chunk("Only")) == {"Only"}
    assert th.text_hit([chunk("Only")], "a.md", {"Other"}) is False


def test_the_file_must_match_for_either_reading() -> None:
    other = chunk("Small", "Small", file="b.md")

    assert th.text_hit([other], "a.md", {"Small"}) is False
    assert th.label_hit([other], "a.md", {"Small"}) is False


def test_one_of_several_acceptable_sections_is_enough() -> None:
    assert th.text_hit([chunk("X", "X | B")], "a.md", {"A", "B"}) is True
