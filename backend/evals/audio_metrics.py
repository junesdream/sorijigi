"""Metrics and score bands for evals/audio_eval.py. Pure numpy: no model, no audio extra needed.

Positives are altered copies of a reference (the right answer is that reference), negatives are
tracks that are not in the collection. The score is the top-1 centered cosine of an input.
"""

from dataclasses import dataclass

import numpy as np


def roc_auc(positives: np.ndarray, negatives: np.ndarray) -> float:
    """P(a random positive scores higher than a random negative); ties count one half."""
    pos, neg = np.asarray(positives, float), np.asarray(negatives, float)
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    wins = (pos[:, None] > neg[None, :]).sum() + 0.5 * (pos[:, None] == neg[None, :]).sum()
    return float(wins / (len(pos) * len(neg)))


def describe(scores: np.ndarray) -> dict[str, float]:
    """n, min, median, max of a group of scores (nan when the group is empty)."""
    s = np.asarray(scores, float)
    if len(s) == 0:
        return {"n": 0, "min": np.nan, "median": np.nan, "max": np.nan}
    median = float(np.median(s))
    return {"n": len(s), "min": float(s.min()), "median": median, "max": float(s.max())}


@dataclass(frozen=True)
class Bands:
    """low: score < low_below. high: score > high_above. medium: everything in between.

    If the groups overlap (lowest positive < highest negative) the limits are the two extremes
    and the zone between them is the overlap. If they do not, `clean` is True and both limits sit
    in the gap between the groups, so there is no medium band to speak of.
    """

    low_below: float
    high_above: float
    clean: bool


def derive_bands(positives: np.ndarray, negatives: np.ndarray) -> Bands:
    lowest_pos, highest_neg = float(np.min(positives)), float(np.max(negatives))
    if lowest_pos > highest_neg:
        middle = (lowest_pos + highest_neg) / 2
        return Bands(middle, middle, clean=True)
    return Bands(lowest_pos, highest_neg, clean=False)


def band_of(score: float, bands: Bands) -> str:
    if score < bands.low_below:
        return "low"
    return "high" if score > bands.high_above else "medium"


def band_counts(scores: np.ndarray, bands: Bands) -> dict[str, int]:
    counts = {"low": 0, "medium": 0, "high": 0}
    for score in scores:
        counts[band_of(float(score), bands)] += 1
    return counts


def split_stability(
    positives: np.ndarray,
    groups: list[str],
    negatives: np.ndarray,
    repeats: int = 200,
    seed: int = 0,
) -> dict[str, float]:
    """How well bands derived from half of the data fit the other half (extremes are fragile).

    `groups[i]` is the reference that positive i was made from: copies of one reference stay
    together, so a reference is never both in the half that sets the limits and in the test half.
    Negatives are split at random. Returns the mean share of unseen positives that land in the
    high / low band and of unseen negatives that land in the low / high band, over `repeats`
    random splits. Good bands: pos_high and neg_low high, pos_low and neg_high near zero.
    """
    pos, neg = np.asarray(positives, float), np.asarray(negatives, float)
    names = sorted(set(groups))
    rng = np.random.default_rng(seed)
    labels = np.array(groups)
    share = {"pos_high": [], "pos_low": [], "neg_low": [], "neg_high": []}
    for _ in range(repeats):
        fit_names = set(rng.permutation(names)[: len(names) // 2])
        fit_pos = np.isin(labels, list(fit_names))
        fit_neg = rng.permutation(len(neg)) < len(neg) // 2
        if not fit_pos.any() or fit_pos.all() or not fit_neg.any() or fit_neg.all():
            continue
        bands = derive_bands(pos[fit_pos], neg[fit_neg])
        test_pos, test_neg = band_counts(pos[~fit_pos], bands), band_counts(neg[~fit_neg], bands)
        share["pos_high"].append(test_pos["high"] / (~fit_pos).sum())
        share["pos_low"].append(test_pos["low"] / (~fit_pos).sum())
        share["neg_low"].append(test_neg["low"] / (~fit_neg).sum())
        share["neg_high"].append(test_neg["high"] / (~fit_neg).sum())
    nan = float("nan")
    return {key: float(np.mean(v)) if v else nan for key, v in share.items()}
