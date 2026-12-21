"""Statistics of the AI-detector probe (evals/probe_stats.py): threshold, intervals, bars and the
generator hold-out on synthetic features. No audio, no model."""

import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("sklearn")
sys.path.insert(0, str(Path(__file__).parents[2] / "evals"))

import probe_stats as ps  # noqa: E402


def test_the_threshold_flags_at_most_half_a_percent_of_human_clips() -> None:
    human = np.linspace(0, 1, 1000)
    t = ps.threshold_for(human)
    assert (human >= t).sum() <= 5
    few = human[:100]
    assert (few >= ps.threshold_for(few)).sum() == 0  # 0.5 % of 100: none allowed


def test_clopper_pearson_bounds_zero_and_some() -> None:
    lo, hi, upper = ps.clopper(0, 300)
    assert lo == 0.0 and 0.009 < upper < 0.011 and hi > upper  # about 3/n for zero errors
    lo, hi, _ = ps.clopper(5, 10)
    assert lo < 0.5 < hi


def test_the_bars_need_both_gated_versions_and_a_low_false_positive_rate() -> None:
    good = {"human": {"rate": 0.002, "upper95": 0.012}, "v5": {"rate": 0.95},
            "v5.5": {"rate": 0.91}}
    assert ps.bars(good)["met"]
    assert not ps.bars({**good, "v5": {"rate": 0.89}})["met"]
    assert not ps.bars({**good, "human": {"rate": 0.002, "upper95": 0.03}})["met"]
    assert not ps.bars({"human": good["human"], "v5": good["v5"]})["met"]  # v5.5 missing


def separable(n_human: int = 120, n_ai: int = 60, shift: float = 3.0, seed: int = 0):
    rng = np.random.default_rng(seed)
    rows = [{"id": f"h{i}", "ai": 0, "group": f"artist{i % 30}", "version": "human",
             "genre": "Rock"} for i in range(n_human)]
    rows += [{"id": f"a{i}", "ai": 1, "group": f"a{i}", "version": "v5" if i % 2 else "v5.5",
              "genre": ""} for i in range(n_ai)]
    x = rng.normal(size=(len(rows), 6))
    x[n_human:, 0] += shift
    return rows, x


def test_a_separable_set_is_found_and_the_hold_out_hides_the_version() -> None:
    rows, x = separable()
    sonics = np.zeros(len(rows))
    chosen = ps.fit_and_choose(rows, x, sonics)
    assert chosen["out_of_fold"]["auc"] > 0.95
    held = chosen["generator_held_out"]["without_v5"]
    assert held["v5"]["n"] == 30 and held["auc"] > 0.9
    report = ps.report_rows(rows, x, sonics, chosen)
    assert report["probe"]["auc"] > 0.95 and report["sonics"]["auc"] == 0.5
    assert set(report["human_by_genre"]) == {"Rock"}
