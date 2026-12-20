"""Numbers of the stage F evaluation (evals/audio_detector_eval.py): rates with intervals, AUC,
the threshold rule. Pure functions of the scores; no model, no audio.

Two kinds of interval, both reported: Clopper-Pearson (the bar of audio_set_bars.py names its
one-sided 95 % upper bound) and a bootstrap over artists, because the tracks of one artist are
not independent (audio_stats.interval).
"""

import math

import numpy as np
from audio_stats import interval
from scipy.stats import beta, rankdata


def cp_interval(k: int, n: int) -> tuple[float, float]:
    """Two-sided 95 % Clopper-Pearson interval of k of n."""
    lo = 0.0 if k == 0 else float(beta.ppf(0.025, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(0.975, k + 1, n - k))
    return lo, hi


def cp_upper(k: int, n: int) -> float:
    """One-sided 95 % upper bound (zero errors in 688 tracks: 0.44 %)."""
    return 1.0 if k == n else float(beta.ppf(0.95, k + 1, n - k))


def rate(rows: list[dict], threshold: float, rng: np.random.Generator) -> dict:
    """Share of the rows flagged (score >= threshold), with both intervals."""
    flags = [(r["artist"], r["score"] >= threshold) for r in rows]
    k, n = sum(f for _, f in flags), len(flags)
    if n == 0:
        return {"n": 0}
    lo, hi = cp_interval(k, n)
    out = {"n": n, "flagged": k, "rate": round(k / n, 4), "cp95": [round(lo, 4), round(hi, 4)],
           "cp_upper_one_sided": round(cp_upper(k, n), 4)}
    if len({a for a, _ in flags}) > 1:
        blo, bhi = interval(flags, rng)
        out["artist_bootstrap95"] = [round(blo, 4), round(bhi, 4)]
        out["artists"] = len({a for a, _ in flags})
    return out


def auc(positive: list[float], negative: list[float]) -> float:
    """P(a positive scores above a negative), ties half: the Mann-Whitney statistic."""
    ranks = rankdata(np.concatenate([positive, negative]))  # ties get their average rank
    n = len(positive)
    return float((ranks[:n].sum() - n * (n + 1) / 2) / (n * len(negative)))


def auc_interval(ai: list[dict], human: list[dict], rng: np.random.Generator,
                 rounds: int = 1000) -> tuple[float, float]:
    """95 % bootstrap interval of the AUC: AI tracks and human artists are resampled."""
    by_artist: dict[str, list[float]] = {}
    for r in human:
        by_artist.setdefault(r["artist"], []).append(r["score"])
    groups = list(by_artist.values())
    ai_scores = np.array([r["score"] for r in ai])
    values = []
    for _ in range(rounds):
        neg = [s for i in rng.integers(0, len(groups), len(groups)) for s in groups[i]]
        pos = ai_scores[rng.integers(0, len(ai_scores), len(ai_scores))]
        values.append(auc(list(pos), neg))
    return float(np.percentile(values, 2.5)), float(np.percentile(values, 97.5))


def pick_threshold(human_scores: list[float], max_fpr: float = 0.005, floor: float = 0.5) -> float:
    """The lowest threshold (two decimals, never below `floor`, the model's own cut) at which at
    most `max_fpr` of these human tracks are flagged. Chosen on the dev partition only."""
    ordered = sorted(human_scores, reverse=True)
    allowed = math.floor(max_fpr * len(ordered))
    cut = ordered[allowed] if allowed < len(ordered) else 0.0  # highest score left unflagged
    return max(floor, math.floor(cut * 100) / 100 + 0.01)
