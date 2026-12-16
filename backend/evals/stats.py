"""Small statistics of the retrieval experiment (plan section 3). Pure functions, no model calls."""

import math
import random


def sign_test_p(gains: int, losses: int) -> float:
    """One-sided exact sign test: the chance of at least `gains` gains among the questions that
    changed, if gains and losses were equally likely. Questions that did not change are left
    out. No change at all gives 1.0."""
    changed = gains + losses
    if changed == 0:
        return 1.0
    return sum(math.comb(changed, i) for i in range(gains, changed + 1)) / 2**changed


def passes_sign_test(gains: int, losses: int, alpha: float = 0.05) -> bool:
    return gains > losses and sign_test_p(gains, losses) <= alpha


def paired_bootstrap(
    diffs: list[float], resamples: int = 10_000, seed: int = 0, level: float = 0.95
) -> tuple[float, float, float]:
    """Mean of the paired differences and its bootstrap interval (resampling the pairs)."""
    if not diffs:
        return 0.0, 0.0, 0.0
    rng = random.Random(seed)
    n = len(diffs)
    means = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(resamples))
    low = means[int((1 - level) / 2 * resamples)]
    high = means[min(resamples - 1, int((1 + level) / 2 * resamples))]
    return sum(diffs) / n, low, high


def percentile(values: list[float], q: float) -> float:
    """The q-th percentile (0-100) by linear interpolation; 0.0 for no values."""
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * q / 100
    low, high = math.floor(position), math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)
