"""Metrics and bands of evals/audio_eval.py. Pure numpy: runs without the audio extra."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "evals"))

from audio_metrics import (  # noqa: E402
    band_counts,
    band_of,
    derive_bands,
    describe,
    roc_auc,
    split_stability,
)


def test_auc_perfect_inverted_and_tied() -> None:
    assert roc_auc(np.array([0.9, 0.8]), np.array([0.1, 0.2])) == 1.0
    assert roc_auc(np.array([0.1]), np.array([0.5, 0.6])) == 0.0
    assert roc_auc(np.array([0.5, 0.5]), np.array([0.5])) == 0.5


def test_auc_of_an_empty_group_is_nan() -> None:
    assert np.isnan(roc_auc(np.array([]), np.array([0.3])))


def test_describe_and_empty_group() -> None:
    d = describe(np.array([0.2, 0.4, 0.9]))
    assert (d["n"], d["min"], d["median"], d["max"]) == (3, 0.2, 0.4, 0.9)
    assert describe(np.array([]))["n"] == 0


def test_overlapping_groups_give_the_extremes_as_limits() -> None:
    positives, negatives = np.array([0.6, 0.8, 0.95]), np.array([0.2, 0.7, 0.85])

    bands = derive_bands(positives, negatives)

    assert (bands.low_below, bands.high_above, bands.clean) == (0.6, 0.85, False)
    assert band_counts(positives, bands) == {"low": 0, "medium": 2, "high": 1}
    assert band_counts(negatives, bands) == {"low": 1, "medium": 2, "high": 0}


def test_the_limits_themselves_are_medium() -> None:
    bands = derive_bands(np.array([0.6, 0.9]), np.array([0.3, 0.8]))

    assert band_of(0.6, bands) == "medium" and band_of(0.8, bands) == "medium"
    assert band_of(0.59, bands) == "low" and band_of(0.81, bands) == "high"


def test_separated_groups_are_clean_with_one_limit_in_the_gap() -> None:
    bands = derive_bands(np.array([0.8, 0.9]), np.array([0.2, 0.4]))

    assert bands.clean and bands.low_below == bands.high_above == pytest.approx(0.6)


def test_split_stability_of_separated_groups_has_no_errors() -> None:
    rng = np.random.default_rng(1)
    positives = rng.uniform(0.8, 1.0, 40)
    groups = [f"ref{i // 4}" for i in range(40)]  # four copies per reference
    negatives = rng.uniform(0.0, 0.5, 20)

    share = split_stability(positives, groups, negatives, repeats=30)

    assert share["pos_low"] == 0 and share["neg_high"] == 0
    assert share["pos_high"] == 1 and share["neg_low"] == 1


def test_split_stability_keeps_copies_of_one_reference_together() -> None:
    # One reference whose copies score far below the rest: when it is in the test half the
    # limits cannot have seen it, so some unseen positives must fall in the low band.
    positives = np.array([0.9] * 36 + [0.1] * 4)
    groups = [f"ref{i // 4}" for i in range(40)]

    share = split_stability(positives, groups, np.array([0.4, 0.5, 0.45, 0.35]), repeats=100)

    assert share["pos_low"] > 0
