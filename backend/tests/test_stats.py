"""evals/stats.py: the decision statistics of the retrieval experiment."""

import pytest
from stats import paired_bootstrap, passes_sign_test, percentile, sign_test_p


def test_sign_test_examples_of_the_plan() -> None:
    assert passes_sign_test(7, 1)  # p = 0.035
    assert not passes_sign_test(8, 2)  # p = 0.055
    assert sign_test_p(7, 1) == pytest.approx(9 / 256)
    assert sign_test_p(8, 2) == pytest.approx(56 / 1024)


def test_sign_test_without_flips_is_not_significant() -> None:
    assert sign_test_p(0, 0) == 1.0
    assert not passes_sign_test(0, 0)


def test_more_losses_than_gains_never_pass() -> None:
    assert not passes_sign_test(1, 9)
    assert sign_test_p(1, 9) > 0.99


def test_sign_test_is_exact_for_small_numbers() -> None:
    assert sign_test_p(1, 0) == 0.5
    assert sign_test_p(3, 0) == 0.125


def test_bootstrap_is_seeded_and_brackets_the_mean() -> None:
    diffs = [1, 0, 1, 1, 0, 0, 1, 1, 0, 1]

    first = paired_bootstrap(diffs, 2000, seed=3)

    assert first == paired_bootstrap(diffs, 2000, seed=3)
    mean, low, high = first
    assert mean == 0.6
    assert low <= mean <= high
    assert 0 <= low and high <= 1


def test_bootstrap_of_identical_pairs_has_no_width() -> None:
    assert paired_bootstrap([0.0, 0.0, 0.0], 500) == (0.0, 0.0, 0.0)
    assert paired_bootstrap([]) == (0.0, 0.0, 0.0)


def test_percentile_interpolates() -> None:
    assert percentile([1, 2, 3, 4, 100], 50) == 3
    assert percentile([10], 95) == 10
    assert percentile([0, 10], 95) == pytest.approx(9.5)
    assert percentile([], 50) == 0.0
