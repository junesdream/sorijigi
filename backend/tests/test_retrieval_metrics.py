"""Rank and hit helpers of evals/retrieval_eval.py: pure functions, no index, no API calls."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "evals"))

from retrieval_metrics import (  # noqa: E402
    distinct_sections,
    fraction,
    hit,
    pool_sizes,
    rank_of,
    rank_of_any,
    reciprocal_rank,
)

RESULTS = [
    ("a.md", "Intro", 0.9),
    ("b.md", "Rules", 0.8),
    ("b.md", "Backfill", 0.7),
    ("c.md", "Rules", 0.6),
]


def test_rank_of_a_file_is_the_position_of_its_first_chunk() -> None:
    assert rank_of(RESULTS, "a.md") == 1
    assert rank_of(RESULTS, "b.md") == 2  # first of its two chunks
    assert rank_of(RESULTS, "c.md") == 4


def test_rank_of_a_section_needs_the_right_file_and_the_right_section() -> None:
    assert rank_of(RESULTS, "b.md", "Backfill") == 3  # skips the wrong section of b.md
    assert rank_of(RESULTS, "c.md", "Rules") == 4
    assert rank_of(RESULTS, "a.md", "Rules") is None  # "Rules" exists, but in other files
    assert rank_of(RESULTS, "b.md", "Intro") is None  # "Intro" exists, but in another file


def test_a_missing_file_or_empty_results_have_no_rank() -> None:
    assert rank_of(RESULTS, "z.md") is None
    assert rank_of([], "a.md") is None
    assert rank_of([], "a.md", "Intro") is None


def test_section_matching_is_exact() -> None:
    assert rank_of(RESULTS, "b.md", "backfill") is None  # no case folding
    assert rank_of(RESULTS, "b.md", "Back") is None  # no prefix match


def test_a_section_hit_is_never_better_than_the_file_hit() -> None:
    for file, section, _ in RESULTS:
        assert rank_of(RESULTS, file, section) >= rank_of(RESULTS, file)


def test_hit_at_k_boundaries() -> None:
    assert [hit(1, 1), hit(2, 1), hit(3, 3), hit(4, 3)] == [1, 0, 1, 0]
    assert hit(None, 3) == 0


def test_fraction_counts_only_scored_values() -> None:
    assert fraction([1, 0, 1, 1]) == "3/4 (75 %)"
    assert fraction([1, "", 0, ""]) == "1/2 (50 %)"  # "" = not scored (no expected section)
    assert fraction([0, 0]) == "0/2 (0 %)"


def test_fraction_is_not_available_without_scored_values() -> None:
    assert fraction([]) == "n/a"
    assert fraction(["", ""]) == "n/a"


# --- the ranked-list helpers of the retrieval experiment -------------------------------------

def test_any_acceptable_section_counts_and_the_best_rank_wins() -> None:
    assert rank_of_any(RESULTS, "b.md", ("Backfill", "Rules")) == 2  # "Rules" is first
    assert rank_of_any(RESULTS, "b.md", ("Nope", "Backfill")) == 3
    assert rank_of_any(RESULTS, "b.md", ("Nope",)) is None


def test_no_sections_means_the_file_only() -> None:
    assert rank_of_any(RESULTS, "c.md") == 4
    assert rank_of_any(RESULTS, "c.md", ()) == 4


def test_reciprocal_rank() -> None:
    assert reciprocal_rank(1) == 1.0
    assert reciprocal_rank(4) == 0.25
    assert reciprocal_rank(None) == 0.0


def test_distinct_sections_keep_the_first_chunk_of_each_section() -> None:
    ranked = [("a.md", "S1", 0.9), ("a.md", "S1", 0.8), ("a.md", "S2", 0.7), ("b.md", "S1", 0.6)]

    assert distinct_sections(ranked) == [("a.md", "S1", 0.9), ("a.md", "S2", 0.7),
                                         ("b.md", "S1", 0.6)]
    assert distinct_sections([]) == []


def test_pool_sizes_count_chunks_per_source() -> None:
    assert pool_sizes(["a", "b", "a", "a"]) == {"a": 3, "b": 1}
