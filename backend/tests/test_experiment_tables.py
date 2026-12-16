"""evals/experiment_tables.py: the counting helpers behind the results tables."""

import experiment_tables as et


def test_counts_read_the_csv_strings_for_hits_and_skip_unscored_rows() -> None:
    assert et.count(["1", "0", "True", "False"]) == "2/4 (50 %)"
    assert et.count([]) == "-"


def test_the_rows_of_a_part_are_chosen_by_set_and_mode_and_empty_values_are_skipped() -> None:
    rows = [
        {"set": "v2", "filter": "filtered", "x": "1"},
        {"set": "v2", "filter": "filtered", "x": ""},
        {"set": "v2", "filter": "unfiltered", "x": "1"},
        {"set": "p1", "filter": "filtered", "x": "0"},
    ]

    assert et.part(rows, ("v2",), "filtered", "x") == ["1"]
    assert len(et.part(rows, ("v2", "p1"), "filtered")) == 3


def test_a_stage_without_values_shows_a_dash() -> None:
    assert et.stage_ms([{"rewrite_ms": ""}], "rewrite_ms") == "-"
    rows = [{"rewrite_ms": "100"}, {"rewrite_ms": "300"}]

    assert et.stage_ms(rows, "rewrite_ms").startswith("200")
