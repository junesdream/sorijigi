"""evals/experiment_gate.py: the gate to the end-to-end stage, on made-up result rows."""

import pytest
from experiment_gate import MAX_ADDED_P95_MS, PRIMARY_SET, apply_gate, flips, paired


def row(set_: str, id_: str, section: bool | str, file: bool = True, ms: float = 100.0,
        mode: str = "filtered") -> dict:
    return {"set": set_, "filter": mode, "id": id_, "section_hit3": section, "file_hit3": file,
            "rewrite_ms": "", "search_ms": ms, "rerank_ms": ""}


def runs(base_hits: list[bool], variant_hits: list[bool], **variant_kw) -> tuple[list, list]:
    base = [row(PRIMARY_SET, f"q{i}", h) for i, h in enumerate(base_hits)]
    variant = [row(PRIMARY_SET, f"q{i}", h, **variant_kw) for i, h in enumerate(variant_hits)]
    return base, variant


def test_paired_skips_rows_without_a_value_and_unmatched_rows() -> None:
    base = [row("v2", "a", True), row("p1", "b", ""), row("v2", "c", False)]
    variant = [row("v2", "a", False), row("p1", "b", ""), row("v2", "zzz", True)]

    pairs = paired(base, variant, "section_hit3")

    assert [(k[2], a, b) for k, a, b in pairs] == [("a", True, False)]


def test_flips_count_gains_and_losses() -> None:
    result = flips([(("s", "f", "1"), False, True), (("s", "f", "2"), True, False),
                    (("s", "f", "3"), True, True), (("s", "f", "4"), False, False)])

    assert (result.n, result.gains, result.losses) == (4, 1, 1)
    assert (result.base_pct, result.variant_pct, result.delta_points) == (50, 50, 0)


def test_a_clear_gain_passes() -> None:
    base, variant = runs([False] * 10 + [True] * 50, [True] * 8 + [False] * 2 + [True] * 50)

    result = apply_gate(base, variant)

    assert result.decision.passed is True
    assert result.primary is not None and result.primary.gains == 8
    assert any("primary" in r for r in result.decision.reasons)


def test_a_gain_that_is_not_significant_fails() -> None:
    # 8 gains against 2 losses: +10 points on 60 questions, but the sign test says p = 0.055
    base_hits = [False] * 8 + [True] * 2 + [True] * 50
    variant_hits = [True] * 8 + [False] * 2 + [True] * 50
    base, variant = runs(base_hits, variant_hits)

    result = apply_gate(base, variant)

    assert result.primary is not None
    assert (result.primary.gains, result.primary.losses) == (8, 2)
    assert result.primary.delta_points == pytest.approx(10)
    assert result.decision.passed is False
    assert any("primary fails" in r for r in result.decision.reasons)


def test_ten_points_pass_and_less_than_eight_fail() -> None:
    base, variant = runs([False] * 6 + [True] * 54, [True] * 60)  # 6 gains = +10 points

    assert apply_gate(base, variant).decision.passed is True

    base, variant = runs([False] * 4 + [True] * 56, [True] * 60)  # 4 gains = +6.7 points

    assert apply_gate(base, variant).decision.passed is False


def test_a_file_hit_loss_above_three_points_blocks_the_gate() -> None:
    base, variant = runs([False] * 10 + [True] * 50, [True] * 10 + [True] * 50)
    base += [row("v2", f"v{i}", True, file=True) for i in range(20)]
    variant += [row("v2", f"v{i}", True, file=(i != 0 and i != 1)) for i in range(20)]  # -10

    result = apply_gate(base, variant)

    assert result.decision.passed is False
    assert any("v2/filtered" in r for r in result.decision.reasons)


def test_a_loss_of_exactly_three_points_is_allowed() -> None:
    base, variant = runs([False] * 10 + [True] * 50, [True] * 60)
    base += [row("v2", f"v{i}", True, file=True) for i in range(100)]
    variant += [row("v2", f"v{i}", True, file=(i >= 3)) for i in range(100)]

    assert apply_gate(base, variant).decision.passed is True


def test_a_missing_primary_metric_never_passes() -> None:
    base = [row("v2", "a", True)]
    variant = [row("v2", "a", True)]

    result = apply_gate(base, variant)

    assert result.decision.passed is False
    assert result.primary is None


def test_latency_over_budget_marks_the_variant_without_blocking_it() -> None:
    base, variant = runs([False] * 10 + [True] * 50, [True] * 60, ms=100 + MAX_ADDED_P95_MS + 50)

    result = apply_gate(base, variant)

    assert result.decision.passed is True
    assert result.decision.live_app_ok is False
    assert result.added_p95_ms > MAX_ADDED_P95_MS


def test_latency_adds_up_the_stages() -> None:
    base, variant = runs([False] * 10 + [True] * 50, [True] * 60)
    for r in variant:
        r.update(rewrite_ms="300", rerank_ms="400")

    result = apply_gate(base, variant)

    assert round(result.added_p95_ms) == 700
    assert result.decision.live_app_ok is True


def test_the_decision_carries_the_thresholds() -> None:
    base, variant = runs([False] * 10 + [True] * 50, [True] * 60)

    decision = apply_gate(base, variant).decision

    assert decision.thresholds["primary_gain_points"] == 8
    assert decision.thresholds["max_file_hit3_loss_points"] == 3
