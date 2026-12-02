"""Markdown of the policy watcher eval results: the block that run_policy_watch.py writes between
the markers of docs/evaluation/policy_watch_eval.md."""

import re
from pathlib import Path

from policy_watch_metrics import (
    Scores,
    answered,
    baseline_scores,
    model_scores,
    topic_agreement,
    total_cost,
    unstable_cases,
)
from policy_watch_schema import AssessmentResult, PolicyWatchCase

START = "<!-- results:start -->"
END = "<!-- results:end -->"


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def _row(name: str, s: Scores) -> str:
    return (f"| {name} | {s.n} | {_pct(s.accuracy)} | {_pct(s.precision)} | {_pct(s.recall)} "
            f"| {_pct(s.f1)} | {s.tp} / {s.fp} / {s.fn} / {s.tn} |")


def _topics(topics: list[str]) -> str:
    return ", ".join(topics) or "-"


def render(
    cases: list[PolicyWatchCase], results: list[AssessmentResult], *, model: str, runs: int,
    date: str,
) -> str:
    done = answered(results)
    hits, relevant_both = topic_agreement(results)
    cost = total_cost(results)
    lines = [
        f"Run on {date} with `{model}`: {len(cases)} cases x {runs} run(s), "
        f"{len(done)} answered, {len(results) - len(done)} failed (failed calls are not scored).",
        "",
        "| | Case runs | Accuracy | Precision | Recall | F1 | TP / FP / FN / TN |",
        "|---|---|---|---|---|---|---|",
        _row("Model", model_scores(results)),
        _row('Baseline "all relevant"', baseline_scores(results)),
        "",
        f"- Topics equal to the label (relevant cases the model called relevant): "
        f"{hits} of {relevant_both}.",
        f"- Cases whose answer changed between runs: {_topics(unstable_cases(results))}.",
        f"- Cost reported by OpenRouter: {'n/a' if cost is None else f'${cost:.4f}'}.",
        "",
        "| Case | Label | Label topics | Model | Model topics | Confidence | Match |",
        "|---|---|---|---|---|---|---|",
    ]
    for case in cases:
        for r in (r for r in results if r.case_id == case.id):
            label = "relevant" if r.label_relevant else "not relevant"
            if r.error is not None or r.predicted_relevant is None:
                lines.append(f"| {case.id} | {label} | {_topics(r.label_topics)} "
                             f"| error | - | - | - |")
                continue
            pred = "relevant" if r.predicted_relevant else "not relevant"
            lines.append(
                f"| {case.id} | {label} | {_topics(r.label_topics)} | {pred} "
                f"| {_topics(r.predicted_topics)} | {r.confidence} "
                f"| {'yes' if r.predicted_relevant == r.label_relevant else 'NO'} |"
            )
    return "\n".join(lines)


def write_block(doc: Path, block: str) -> None:
    """Replace what stands between the markers of `doc` with `block`."""
    text = doc.read_text()
    pattern = re.compile(f"{re.escape(START)}.*?{re.escape(END)}", re.DOTALL)
    if not pattern.search(text):
        raise SystemExit(f"{doc} has no {START} ... {END} block")
    doc.write_text(pattern.sub(lambda _: f"{START}\n{block}\n{END}", text))
