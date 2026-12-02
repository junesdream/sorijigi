"""Policy watcher: the comparison of a snapshot with a live page (difflib), no model."""

from policy_watch_helpers import SECTIONS, URL, page_html, snapshot_md

from music_rights_agent.policy_watch import diff
from music_rights_agent.policy_watch.convert import html_to_markdown
from music_rights_agent.policy_watch.diff import compare, passages, word_diff

CREDIT = SECTIONS["AI credits"][0]
SNAPSHOT = snapshot_md(URL)


def page(sections: dict = SECTIONS, extra: str = "") -> str:
    return html_to_markdown(page_html(sections, extra), "utf-8")


def changed_sections(first: str, second: str = SECTIONS["AI credits"][1]) -> dict:
    return {"AI credits": [first, second], "Payouts": SECTIONS["Payouts"]}


# --- passages ---------------------------------------------------------------------------------


def test_passages_are_the_long_lines_below_a_section_heading_with_the_marks_removed() -> None:
    markdown = (
        "# Title line that is long enough to count\n\nIntro text before any section heading.\n\n"
        "## Credits\n\nShort line\n\n**Creators** must [label](https://x.y) AI vocals.\n\n"
        "* A list item that is long enough to be kept\n\n| a | b | and a table row long enough |\n"
        "| --- | --- |\n"
    )

    found = passages(markdown, only_sections=True)

    assert [(p.section, p.text) for p in found] == [
        ("Credits", "Creators must label AI vocals."),
        ("Credits", "A list item that is long enough to be kept"),
        ("Credits", "a b and a table row long enough"),
    ]  # "Short line" is too short; the intro is above the first "##", like in the index


def test_a_gap_marker_inside_a_line_splits_the_passage() -> None:
    markdown = "## S\n\nFirst part of the text goes here […] second part of the text goes here\n"

    assert [p.text for p in passages(markdown, only_sections=True)] == [
        "First part of the text goes here",
        "second part of the text goes here",
    ]


# --- compare ----------------------------------------------------------------------------------


def test_the_same_text_with_other_markup_around_it_is_unchanged() -> None:
    result = compare(SNAPSHOT, page(extra="<p>New section about something else entirely.</p>"))

    assert result.changes == [] and result.omitted == 0
    assert result.found_share == 1.0


def test_case_punctuation_and_line_breaks_do_not_count_as_changes() -> None:
    live = "## Whatever\n\nCREATORS must label AI generated vocals with an AI credit when they\n" \
           "upload a track!\n"

    result = compare(f"## AI\n\n{CREDIT}\n", live)

    assert result.changes == [] and result.found_share == 1.0


def test_one_changed_word_is_a_change_with_a_word_diff() -> None:
    live = page(changed_sections(CREDIT.replace("must", "may")))

    result = compare(SNAPSHOT, live)

    [change] = result.changes
    assert change.kind == "changed" and change.section == "AI credits"
    assert "[-must-] {+may+}" in change.diff
    assert change.before == CREDIT and change.after == CREDIT.replace("must", "may")
    assert 0.5 < result.found_share <= 1.0


def test_a_passage_that_is_gone_is_removed() -> None:
    gone = {"AI credits": [SECTIONS["AI credits"][1]], "Payouts": SECTIONS["Payouts"]}

    result = compare(SNAPSHOT, page(gone))

    [change] = result.changes
    assert change.kind == "removed" and change.after is None and change.before == CREDIT
    assert change.diff == f"[-{CREDIT}-]"


def test_text_that_is_only_on_the_page_is_not_reported() -> None:
    extra = "<p>A completely new paragraph about refunds and invoices for subscribers.</p>"

    assert compare(SNAPSHOT, page(extra=extra)).changes == []


def test_a_page_that_has_none_of_the_snapshot_is_not_comparable() -> None:
    other = "<html><body><p>Please enable JavaScript to view this page properly.</p></body></html>"

    result = compare(SNAPSHOT, html_to_markdown(other.encode(), "utf-8"))

    assert result.found_share < diff.MIN_FOUND_SHARE


def test_a_snapshot_without_passages_has_nothing_found() -> None:
    assert compare("# Only a title\n", page()).found_share == 0.0


def test_the_changes_are_capped_and_the_rest_is_counted() -> None:
    many = {"S": [f"Paragraph number {i} says that creators must follow rule {i}."
                  for i in range(30)]}
    live = {"S": ["Zebra quartz vortex lorem ipsum dolor sit amet consectetur."]}
    # the page shares no word with the passages: every one of them is "removed"
    result = compare(snapshot_md(URL, many), page(live))

    assert len(result.changes) == diff.MAX_CHANGES
    assert result.omitted == 30 - diff.MAX_CHANGES


def test_long_texts_are_shortened() -> None:
    long = "word " * 600
    result = compare(f"## S\n\n{long}\n", "Nothing alike lives on this page at all, it says.\n")

    assert len(result.changes[0].before) <= diff.MAX_TEXT_CHARS


# --- word_diff --------------------------------------------------------------------------------


def test_word_diff_marks_removed_and_added_words() -> None:
    assert word_diff("a b c", "a x c") == "a [-b-] {+x+} c"
    assert word_diff("a b", "a b c") == "a b {+c+}"


def test_word_diff_shortens_long_unchanged_runs_but_keeps_the_edges() -> None:
    words = [f"w{i}" for i in range(40)]
    before = " ".join(words)
    after = " ".join(["x", *words[1:20], "y", *words[21:]])

    text = word_diff(before, after)

    assert "[-w0-] {+x+}" in text and "[-w20-] {+y+}" in text
    assert "…" in text and len(text) < len(before)
