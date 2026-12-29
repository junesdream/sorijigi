"""Fitting and judging the AI-detector probe (evals/audio_probe_eval.py). No audio, no model.

The probe is a logistic regression on standardized CLAP embeddings. Human clips are grouped by
artist in every split, so no artist is on both sides of one. Rates come with Clopper-Pearson
intervals; the false-positive bar takes the one-sided 95 % upper bound, as stage F does.
"""

from collections import defaultdict

import numpy as np
from audio_metrics import roc_auc
from scipy.stats import beta
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

CS = (0.001, 0.01, 0.1, 1.0, 10.0)
FOLDS = 5
FALSE_ALARM = 0.005  # stage F's rate: at most 0.5 % of human clips flagged
SONICS_THRESHOLD = 0.78  # stage F's fixed threshold (audio/constants.py DETECTOR_THRESHOLD)
GATED = ("v5", "v5.5")  # stage F's bar: >= 90 % of these
BAR_TPR, BAR_FPR, BAR_FPR_UPPER = 0.90, 0.005, 0.02


def clopper(k: int, n: int) -> tuple[float, float, float]:
    """(two-sided 95 % low, two-sided 95 % high, one-sided 95 % upper) for k of n."""
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    lo = beta.ppf(0.025, k, n - k + 1) if k else 0.0
    hi = beta.ppf(0.975, k + 1, n - k) if k < n else 1.0
    upper = beta.ppf(0.95, k + 1, n - k) if k < n else 1.0
    return float(lo), float(hi), float(upper)


def threshold_for(human_scores: np.ndarray) -> float:
    """Lowest score that at most FALSE_ALARM of the human clips reach (flagged: score >= it)."""
    ranked = np.sort(human_scores)[::-1]
    allowed = int(FALSE_ALARM * len(ranked))
    return float(np.nextafter(ranked[allowed], 1.0)) if len(ranked) > allowed else 0.0


Fitted = tuple[LogisticRegression, np.ndarray, np.ndarray]


def _fit(x: np.ndarray, y: np.ndarray, c: float) -> Fitted:
    mean, std = x.mean(axis=0), x.std(axis=0) + 1e-8
    model = LogisticRegression(C=c, class_weight="balanced", max_iter=5000)
    model.fit((x - mean) / std, y)
    return model, mean, std


def _score(fitted: Fitted, x: np.ndarray) -> np.ndarray:
    model, mean, std = fitted
    return model.predict_proba((x - mean) / std)[:, 1]


def out_of_fold(rows: list[dict], x: np.ndarray, c: float, hide: str | None = None) -> np.ndarray:
    """Scores of each row from a model that did not see its artist (or track); with `hide`, the
    AI tracks of that version are never trained on and are scored by every fold (mean)."""
    y = np.array([r["ai"] for r in rows])
    groups = [r["group"] for r in rows]
    scores, seen = np.zeros(len(rows)), np.zeros(len(rows))
    for train, test in GroupKFold(FOLDS).split(x, y, groups):
        train = [i for i in train if hide is None or rows[i]["version"] != hide]
        fitted = _fit(x[train], y[train], c)
        targets = sorted(set(test) | ({i for i, r in enumerate(rows) if r["version"] == hide}
                                      if hide else set()))
        scores[targets] += _score(fitted, x[targets])
        seen[targets] += 1
    return scores / np.maximum(seen, 1)


def rates(rows: list[dict], scores: np.ndarray, t: float) -> dict:
    """Flag counts per version at threshold t, the human false-positive rate and the AUC."""
    by = defaultdict(list)
    for r, s in zip(rows, scores, strict=True):
        by[r["version"]].append(s >= t)
    human = np.array([s for r, s in zip(rows, scores, strict=True) if not r["ai"]])
    ai = np.array([s for r, s in zip(rows, scores, strict=True) if r["ai"]])
    out = {"auc": round(roc_auc(ai, human), 3), "threshold": t}
    for version, flags in sorted(by.items()):
        k, n = int(sum(flags)), len(flags)
        lo, hi, upper = clopper(k, n)
        out[version] = {"flagged": k, "n": n, "rate": round(k / n, 4),
                        "ci95": [round(lo, 4), round(hi, 4)], "upper95": round(upper, 4)}
    return out


def bars(r: dict) -> dict:
    human = r.get("human", {"rate": 1.0, "upper95": 1.0})
    tpr_ok = all(r.get(v, {"rate": 0.0})["rate"] >= BAR_TPR for v in GATED)
    fpr_ok = human["rate"] <= BAR_FPR and human["upper95"] < BAR_FPR_UPPER
    return {"tpr_v5_v5.5_ok": tpr_ok, "fpr_ok": fpr_ok, "met": tpr_ok and fpr_ok}


def fit_and_choose(rows: list[dict], x: np.ndarray, sonics: np.ndarray) -> dict:
    """C by grouped cross-validation, the threshold from out-of-fold human scores, the
    generator hold-outs, SONICS on the same clips, and the final weights (all dev rows)."""
    y = np.array([r["ai"] for r in rows])
    aucs = {}
    for c in CS:
        oof = out_of_fold(rows, x, c)
        aucs[c] = roc_auc(oof[y == 1], oof[y == 0])
    best = max(CS, key=lambda c: (round(aucs[c], 3), -c))  # ties: the stronger regularization
    oof = out_of_fold(rows, x, best)
    t = threshold_for(oof[y == 0])
    held = {}
    for version in GATED:
        hidden = out_of_fold(rows, x, best, hide=version)
        held[f"without_{version}"] = rates(rows, hidden, threshold_for(hidden[y == 0]))
    model, mean, std = _fit(x, y, best)
    return {
        "n_human": int((y == 0).sum()), "n_ai": int(y.sum()),
        "auc_by_c": {str(c): round(a, 3) for c, a in aucs.items()}, "c": best,
        "out_of_fold": rates(rows, oof, t), "generator_held_out": held,
        "sonics": rates(rows, sonics, SONICS_THRESHOLD),
        "weights": {"coef": model.coef_[0].tolist(), "intercept": float(model.intercept_[0]),
                    "mean": mean.tolist(), "std": std.tolist(), "threshold": t}}


def report_rows(rows: list[dict], x: np.ndarray, sonics: np.ndarray, chosen: dict) -> dict:
    w = chosen["weights"]
    z = (x - np.array(w["mean"])) / np.array(w["std"])
    scores = 1 / (1 + np.exp(-(z @ np.array(w["coef"]) + w["intercept"])))
    probe = rates(rows, scores, w["threshold"])
    son = rates(rows, sonics, SONICS_THRESHOLD)
    genres = defaultdict(lambda: [0, 0])
    for r, s in zip(rows, scores, strict=True):
        if not r["ai"]:
            genres[r["genre"] or "?"][0] += s >= w["threshold"]
            genres[r["genre"] or "?"][1] += 1
    return {"probe": probe, "probe_bars": bars(probe), "sonics": son, "sonics_bars": bars(son),
            "human_by_genre": {g: f"{k} of {n}" for g, (k, n) in sorted(genres.items())},
            "scores": [{"id": r["id"], "version": r["version"], "probe": round(float(s), 4),
                        "sonics": round(float(q), 4)}
                       for r, s, q in zip(rows, scores, sonics, strict=True)]}
