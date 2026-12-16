"""evals/e2e_compare.py: scored rows (exclusions, errors), the paired units, instability."""

from types import SimpleNamespace as NS

import e2e_compare as ec


def record(case: str, check: str, run: int, verdict: str, money: str, error: str | None = None):
    finding = NS(verdict=verdict, monetization=money)
    return NS(case_id=case, check=check, run=run, error=error, finding=finding)


def labels(**expected) -> dict:
    """{case: NS(expected={check: NS(verdict, expected_monetization)})}"""
    return {case: NS(expected={check: NS(verdict=v, expected_monetization=m)
                               for check, (v, m) in checks.items()})
            for case, checks in expected.items()}


LABELS = labels(c1={"license": ("allowed", "allowed"), "spotify": ("not_allowed", None)})


def rows_of(*records, exclusions=frozenset(), drop=frozenset()) -> list[dict]:
    return ec.scored_rows(NS(findings=list(records)), LABELS, exclusions, drop)


def test_a_right_answer_is_scored_and_a_check_without_monetization_label_is_not() -> None:
    rows = rows_of(record("c1", "license", 1, "allowed", "allowed"),
                   record("c1", "spotify", 1, "not_allowed", "unclear"))

    assert [(r["verdict_ok"], r["money_ok"]) for r in rows] == [(True, True), (True, None)]


def test_an_errored_check_counts_as_wrong_not_as_missing() -> None:
    rows = rows_of(record("c1", "license", 1, "unclear", "unclear", error="timed out"))

    assert (rows[0]["verdict_ok"], rows[0]["money_ok"], rows[0]["error"]) == (False, False, True)


def test_with_completed_only_an_errored_check_is_left_out_of_the_score() -> None:
    record_ = record("c1", "license", 1, "unclear", "unclear", error="timed out")
    rows = ec.scored_rows(NS(findings=[record_]), LABELS, completed_only=True)

    assert (rows[0]["verdict_ok"], rows[0]["money_ok"], rows[0]["error"]) == (None, None, True)
    assert ec.share(rows, "verdict_ok") == (0, 0)


def test_an_excluded_label_is_skipped_on_its_own_and_a_dropped_case_is_gone() -> None:
    skip = frozenset({("c1", "license", "monetization")})
    rows = rows_of(record("c1", "license", 1, "allowed", "unclear"), exclusions=skip)

    assert (rows[0]["verdict_ok"], rows[0]["money_ok"]) == (True, None)
    assert rows_of(record("c1", "license", 1, "allowed", "allowed"), drop=frozenset({"c1"})) == []


def test_the_paired_comparison_uses_the_share_of_runs_per_check() -> None:
    base = rows_of(*[record("c1", "license", r, "allowed", "allowed") for r in (1, 2)])
    variant = rows_of(record("c1", "license", 1, "allowed", "allowed"),
                      record("c1", "license", 2, "unclear", "unclear"))

    text, better, worse = ec.paired(base, variant, "verdict_ok")

    assert worse == [("c1", "license")] and better == []
    assert "-50.0 points" in text and "over 1 checks" in text


def test_instability_counts_checks_with_two_different_verdicts() -> None:
    rows = rows_of(record("c1", "license", 1, "allowed", "allowed"),
                   record("c1", "license", 2, "unclear", "allowed"),
                   record("c1", "spotify", 1, "not_allowed", "unclear"),
                   record("c1", "spotify", 2, "not_allowed", "unclear"))

    assert ec.unstable(rows) == 1


def test_percentages_and_per_run_ranges_handle_an_empty_selection() -> None:
    assert ec.pct(0, 0) == "-"
    rows = rows_of(record("c1", "license", 1, "allowed", "allowed"),
                   record("c1", "license", 2, "unclear", "allowed"))
    assert ec.per_run(rows, "verdict_ok") == "mean 50.0, min 0, max 100"
