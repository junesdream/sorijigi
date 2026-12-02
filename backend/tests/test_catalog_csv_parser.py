"""parse_catalog_csv on its own: no app, no database."""

import pytest

from music_rights_agent.api.catalog_csv import MAX_ERRORS, CatalogCsvError, parse_catalog_csv

HEADER = "title,artist,ai_tool,target_platforms,monetize"


def parse(*lines: str):
    return parse_catalog_csv("\n".join(lines).encode())


def errors_of(*lines: str) -> list[tuple[int, str | None, str]]:
    with pytest.raises(CatalogCsvError) as caught:
        parse(*lines)
    return [(e.row, e.field, e.message) for e in caught.value.errors]


def test_rows_become_track_inputs_in_file_order() -> None:
    tracks = parse(HEADER, "A,X,suno,spotify,true", "B,Y,none,deezer|soundcloud,no")

    assert [(t.title, t.artist, t.ai_tool.value, t.monetize) for t in tracks] == [
        ("A", "X", "suno", True),
        ("B", "Y", "none", False),
    ]
    assert [p.value for p in tracks[1].target_platforms] == ["deezer", "soundcloud"]


def test_a_semicolon_header_gives_semicolon_cells() -> None:
    [track] = parse(HEADER.replace(",", ";"), "A;X;suno;spotify;true")

    assert (track.title, track.artist) == ("A", "X")


def test_a_semicolon_inside_a_comma_file_is_text() -> None:
    header = HEADER + ",notes"

    [track] = parse(header, 'A,X,suno,spotify,true,"one; two; three; four"')

    assert track.notes == "one; two; three; four"


def test_a_quoted_cell_may_hold_commas_and_line_breaks() -> None:
    [track] = parse(HEADER + ",notes", 'A,X,suno,spotify,true,"line 1,\nline 2"')

    assert track.notes == "line 1,\nline 2"


def test_header_names_are_trimmed_and_case_insensitive() -> None:
    [track] = parse(" Title , ARTIST,Ai_Tool ,target_platforms,Monetize", "A,X,suno,spotify,true")

    assert track.title == "A"


def test_a_short_row_reports_the_missing_required_cell() -> None:
    assert errors_of(HEADER, "A,X,suno,spotify") == [(1, "monetize", "Field required")]


def test_a_bad_list_item_is_reported_with_its_position() -> None:
    errors = errors_of(HEADER, "A,X,suno,spotify|myspace,true")

    assert [(row, field) for row, field, _ in errors] == [(1, "target_platforms.1")]


def test_rows_are_numbered_without_blank_lines() -> None:
    errors = errors_of(HEADER, "A,X,suno,spotify,true", "", "B,X,suno,spotify,perhaps")

    assert [(row, field) for row, field, _ in errors] == [(2, "monetize")]


def test_a_cell_of_a_row_is_not_matched_to_the_wrong_column_after_empty_cells() -> None:
    [track] = parse(HEADER + ",notes,distributor", "A,X,suno,spotify,true,,amuse")

    assert track.notes == "" and track.distributor.value == "amuse"


def test_a_file_of_only_empty_rows_has_no_tracks() -> None:
    assert errors_of(HEADER, ",,,,", " , ,,,") == [(0, None, "Add at least one track.")]


def test_the_number_of_reported_errors_is_capped() -> None:
    bad = ["x,x,x,x,x"] * 20  # every row: ai_tool, target_platforms and monetize are invalid

    with pytest.raises(CatalogCsvError) as caught:
        parse(HEADER, *bad)

    assert len(caught.value.errors) == MAX_ERRORS
