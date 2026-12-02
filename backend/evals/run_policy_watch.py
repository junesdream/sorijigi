"""Policy watcher eval: does the model call a difference relevant when a person would?

14 synthetic differences (evals/policy_watch_cases.json), each built from a real passage of a
snapshot in data/policies: 7 that change what a creator must disclose or the monetization rules
(one is a subtle new "unless" exception), 7 that do not (dates, figures, typos, link text and
three hard negatives: real rule changes that are neither disclosure nor monetization). Only the
assessment step runs (`policy_watch/assess.py`, the same call as in a check): the differences are
made from the case (`diff.word_diff`), no page is fetched. One model call per case and run;
nothing else is read or written except the result files. Scored: accuracy, precision and recall
of "relevant" against the baseline "every change is relevant", plus topic agreement and
stability over runs.
Run from backend/:
  uv run python evals/run_policy_watch.py [--runs N] [--case <id>] [--no-doc]
Writes evals/results/policy_watch_eval.json and the results block of
docs/evaluation/policy_watch_eval.md.
"""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from policy_watch_report import render, write_block
from policy_watch_schema import AssessmentResult, PolicyWatchCase

from music_rights_agent.config import get_settings
from music_rights_agent.policy_watch.assess import AssessmentError, assess_change
from music_rights_agent.policy_watch.diff import passages, word_diff
from music_rights_agent.policy_watch.snapshots import Snapshot, load_snapshots
from music_rights_agent.schemas.policy_watch import SectionChange

HERE = Path(__file__).parent
CASES_PATH = HERE / "policy_watch_cases.json"
RESULTS_PATH = HERE / "results" / "policy_watch_eval.json"
DOC_PATH = HERE.parent.parent / "docs" / "evaluation" / "policy_watch_eval.md"
CONCURRENCY = 3  # like a check (policy_watch/runner.py)


def load_cases(path: Path = CASES_PATH) -> list[PolicyWatchCase]:
    cases = [PolicyWatchCase.model_validate(item) for item in json.loads(path.read_text())]
    ids = [c.id for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("case ids must be unique")
    return cases


def problems(cases: list[PolicyWatchCase], snapshots: dict[str, Snapshot]) -> list[str]:
    """Cases whose `before` is not a passage of the section of a real snapshot."""
    found = []
    for case in cases:
        snapshot = snapshots.get(case.file)
        if snapshot is None:
            found.append(f"{case.id}: no snapshot {case.file}")
        elif not any(p.section == case.section and p.text == case.before
                     for p in passages(snapshot.text, only_sections=True)):
            found.append(f"{case.id}: `before` is not a passage of '{case.section}' in {case.file}")
    return found


def change_of(case: PolicyWatchCase) -> SectionChange:
    """The difference as a check would store it for a passage found again, but edited."""
    return SectionChange(
        section=case.section, kind="changed", before=case.before, after=case.after,
        diff=word_diff(case.before, case.after),
    )


async def assess_case(
    case: PolicyWatchCase, snapshot: Snapshot, run: int, gate: asyncio.Semaphore
) -> AssessmentResult:
    base = AssessmentResult(
        case_id=case.id, run=run, label_relevant=case.relevant, label_topics=case.topics
    )
    async with gate:
        try:
            assessment, cost = await assess_change(snapshot, [change_of(case)])
        except AssessmentError as exc:
            return base.model_copy(update={"error": str(exc)})
    return base.model_copy(update={
        "predicted_relevant": assessment.relevant, "predicted_topics": assessment.topics,
        "confidence": assessment.confidence, "summary": assessment.summary,
        "reasoning": assessment.reasoning, "cost_usd": cost,
    })


async def run_all(
    cases: list[PolicyWatchCase], snapshots: dict[str, Snapshot], runs: int
) -> list[AssessmentResult]:
    gate = asyncio.Semaphore(CONCURRENCY)
    jobs = [assess_case(case, snapshots[case.file], run, gate)
            for run in range(1, runs + 1) for case in cases]
    results = await asyncio.gather(*jobs)
    order = {case.id: i for i, case in enumerate(cases)}
    return sorted(results, key=lambda r: (order[r.case_id], r.run))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--runs", type=int, default=1, help="repetitions of every case")
    parser.add_argument("--case", help="only this case id (a quick look; not for the doc)")
    parser.add_argument("--no-doc", action="store_true", help="do not write the doc block")
    args = parser.parse_args()

    settings = get_settings()
    snapshots = {s.file: s for s in load_snapshots(settings.policies_dir)}
    cases = load_cases()
    if mismatches := problems(cases, snapshots):
        sys.exit("Cases do not match the snapshots:\n" + "\n".join(mismatches))
    if args.case:
        cases = [c for c in cases if c.id == args.case]
        if not cases:
            sys.exit(f"No case {args.case!r}")
        args.no_doc = True  # a partial run must not replace the full results in the doc

    results = asyncio.run(run_all(cases, snapshots, args.runs))
    date = datetime.now(UTC).date().isoformat()
    model = settings.agent_model
    RESULTS_PATH.parent.mkdir(exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(
        {"date": date, "model": model, "runs": args.runs,
         "results": [r.model_dump(mode="json") for r in results]}, indent=2) + "\n")
    block = render(cases, results, model=model, runs=args.runs, date=date)
    if not args.no_doc:
        write_block(DOC_PATH, block)
    print(block)


if __name__ == "__main__":
    main()
