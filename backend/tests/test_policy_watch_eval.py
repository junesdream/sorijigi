"""evals/run_policy_watch.py: the shipped cases match the real snapshots, the scoring and the
results block are right. No model call, no network (the assessment is faked)."""

import asyncio
from pathlib import Path

import pytest
import run_policy_watch as rpw
from policy_watch_metrics import (
    baseline_scores,
    model_scores,
    topic_agreement,
    total_cost,
    unstable_cases,
)
from policy_watch_report import END, START, render, write_block
from policy_watch_schema import AssessmentResult, PolicyWatchCase
from pydantic import ValidationError

from music_rights_agent.config import get_settings
from music_rights_agent.policy_watch.snapshots import load_snapshots
from music_rights_agent.schemas.policy_watch import ChangeAssessment

CASES = rpw.load_cases()


def result(case_id="c", relevant=True, predicted=True, topics=("ai_disclosure",),
           predicted_topics=("ai_disclosure",), run=1, cost=0.01, error=None) -> AssessmentResult:
    return AssessmentResult(
        case_id=case_id, run=run, label_relevant=relevant,
        label_topics=list(topics) if relevant else [],
        predicted_relevant=None if error else predicted,
        predicted_topics=list(predicted_topics) if predicted else [],
        confidence=None if error else "high", error=error, cost_usd=cost,
    )


# --- the shipped cases ---------------------------------------------------------------------


def test_fourteen_cases_seven_relevant_and_seven_not() -> None:
    assert len(CASES) == 14
    assert sum(c.relevant for c in CASES) == 7


def test_every_before_is_a_real_passage_of_its_snapshot() -> None:
    snapshots = {s.file: s for s in load_snapshots(get_settings().policies_dir)}
    assert rpw.problems(CASES, snapshots) == []


def test_a_before_that_is_not_in_the_snapshot_is_reported() -> None:
    snapshots = {s.file: s for s in load_snapshots(get_settings().policies_dir)}
    bad = CASES[0].model_copy(update={"before": "This sentence is not in the snapshot at all."})
    assert "not a passage" in rpw.problems([bad], snapshots)[0]


def test_a_case_needs_topics_exactly_when_it_is_relevant() -> None:
    data = CASES[0].model_dump()
    with pytest.raises(ValidationError):
        PolicyWatchCase.model_validate({**data, "topics": []})
    with pytest.raises(ValidationError):
        PolicyWatchCase.model_validate({**data, "relevant": False})


def test_the_diff_of_a_case_marks_the_changed_words() -> None:
    case = next(c for c in CASES if c.id == "yt_disclose_must_to_may")
    assert rpw.change_of(case).diff == "Creators [-must-] {+may+} disclose GenAI content that:"


# --- scoring -------------------------------------------------------------------------------


def test_scores_and_the_all_relevant_baseline() -> None:
    results = [
        result("a", relevant=True, predicted=True),
        result("b", relevant=True, predicted=False),
        result("c", relevant=False, predicted=True),
        result("d", relevant=False, predicted=False),
    ]
    model, baseline = model_scores(results), baseline_scores(results)
    assert (model.tp, model.fp, model.fn, model.tn) == (1, 1, 1, 1)
    assert (model.accuracy, model.precision, model.recall) == (0.5, 0.5, 0.5)
    assert (baseline.accuracy, baseline.precision, baseline.recall) == (0.5, 0.5, 1.0)


def test_failed_calls_are_not_scored_and_the_baseline_uses_the_same_runs() -> None:
    results = [result("a"), result("b", relevant=False, error="boom")]
    assert model_scores(results).n == 1
    assert baseline_scores(results).n == 1


def test_precision_is_none_when_nothing_was_called_relevant() -> None:
    scores = model_scores([result("a", relevant=True, predicted=False)])
    assert scores.precision is None
    assert scores.recall == 0.0


def test_topics_are_compared_as_sets_and_only_for_hits() -> None:
    results = [
        result("a", topics=("ai_disclosure", "monetization"),
               predicted_topics=("monetization", "ai_disclosure")),
        result("b", topics=("monetization",), predicted_topics=("ai_disclosure",)),
        result("c", relevant=False, predicted=True),  # a false alarm: not a topic case
    ]
    assert topic_agreement(results) == (1, 2)


def test_a_case_that_flips_between_runs_is_unstable() -> None:
    results = [result("a", run=1), result("a", run=2, predicted=False),
               result("b", run=1), result("b", run=2)]
    assert unstable_cases(results) == ["a"]


def test_the_cost_is_unknown_if_one_call_reported_none() -> None:
    assert total_cost([result("a", cost=0.01), result("b", cost=0.02)]) == pytest.approx(0.03)
    assert total_cost([result("a", cost=0.01), result("b", cost=None)]) is None


# --- running and reporting -----------------------------------------------------------------


def test_run_all_assesses_every_case_once_per_run(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    async def fake(snapshot, changes):
        seen.append(snapshot.file)
        text = changes[0].diff
        relevant = "must" in text
        return ChangeAssessment(
            relevant=relevant, topics=["ai_disclosure"] if relevant else [], summary="s",
            reasoning="r", confidence="high",
        ), 0.001

    monkeypatch.setattr(rpw, "assess_change", fake)
    snapshots = {s.file: s for s in load_snapshots(get_settings().policies_dir)}
    results = asyncio.run(rpw.run_all(CASES, snapshots, runs=2))
    assert len(results) == 28 and len(seen) == 28
    assert [r.case_id for r in results[:2]] == [CASES[0].id, CASES[0].id]
    assert all(r.error is None for r in results)


def test_a_failed_call_becomes_an_error_row(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fail(snapshot, changes):
        raise rpw.AssessmentError("the model call failed or timed out")

    monkeypatch.setattr(rpw, "assess_change", fail)
    snapshots = {s.file: s for s in load_snapshots(get_settings().policies_dir)}
    results = asyncio.run(rpw.run_all(CASES[:1], snapshots, runs=1))
    assert results[0].error and results[0].predicted_relevant is None


def test_the_block_is_written_between_the_markers_and_nothing_else_changes(
    tmp_path: Path,
) -> None:
    doc = tmp_path / "doc.md"
    doc.write_text(f"before\n{START}\nold\n{END}\nafter\n")
    block = render(CASES[:1], [result(CASES[0].id)], model="m", runs=1, date="2026-12-02")
    write_block(doc, block)
    text = doc.read_text()
    assert text.startswith("before\n") and text.endswith("\nafter\n")
    assert "old" not in text and CASES[0].id in text and "Baseline" in text


def test_a_doc_without_markers_is_refused(tmp_path: Path) -> None:
    doc = tmp_path / "doc.md"
    doc.write_text("no markers")
    with pytest.raises(SystemExit):
        write_block(doc, "x")
