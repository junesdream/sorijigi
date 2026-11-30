"""evals/baseline_eval.py: the summary per arm and the printed report. No API calls."""

import baseline_eval as be


def test_the_summary_counts_completion_cost_repeats_and_time_per_arm() -> None:
    results = [
        be.ArmResult("harness", "a", True, 0.10, 1, 20.0),
        be.ArmResult("harness", "b", True, None, 1, 30.0),
        be.ArmResult("harness", "c", None, None, 0, 0.0),  # not tested: left out
        be.ArmResult("simple", "a", False, 0.20, 3, 40.0, ["x: boom"]),
        be.ArmResult("simple", "b", True, 0.25, 3, 50.0),
    ]
    s = be.summarize(results)
    assert s["harness"] == {"cases": 2, "completed": 2, "completion_pct": 100.0, "cost_usd": 0.1,
                            "cost_unknown": 1, "repeated_checks": 2, "seconds": 50.0}
    assert s["simple"] == {"cases": 2, "completed": 1, "completion_pct": 50.0, "cost_usd": 0.45,
                           "cost_unknown": 0, "repeated_checks": 6, "seconds": 90.0}


def test_the_report_prints_every_arm_and_the_summary(capsys) -> None:
    results = [be.ArmResult("harness", "a", True, 0.1, 1, 2.0),
               be.ArmResult("simple", "a", False, None, 3, 4.0, ["a: boom"])]
    be.print_report(results, be.summarize(results))
    out = capsys.readouterr().out
    assert "harness | a | yes | 1 | $0.1000" in out and "simple | a | NO | 3 | n/a" in out
    assert "simple: completion 0/1 = 0.0%" in out
