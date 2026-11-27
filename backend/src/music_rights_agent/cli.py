"""Run the graph on one case file: python -m music_rights_agent.cli <case.json>
Continue an interrupted run (crash, Ctrl+C):  python -m music_rights_agent.cli --resume <thread_id>

The graph pauses at human review: the draft report is shown, you approve or reject it in the
terminal, and the run is resumed with that decision. The thread_id is printed at the start; every
step is checkpointed, so a resumed run continues at the step that was interrupted.
"""

import argparse
import asyncio
from datetime import UTC, datetime
from pathlib import Path

from langgraph.types import Command

from music_rights_agent.graph.builder import build_graph, run_config
from music_rights_agent.graph.runner import initial_state, run_kwargs
from music_rights_agent.rag.ingest import build_index
from music_rights_agent.schemas.eval import EvalCase
from music_rights_agent.schemas.report import Report
from music_rights_agent.schemas.review import ReviewAction, ReviewDecision

ANSWERS = {"a": ReviewAction.APPROVE, "approve": ReviewAction.APPROVE,
           "r": ReviewAction.REJECT, "reject": ReviewAction.REJECT}


def print_report(report: Report) -> None:
    print(f"\n=== Report ({report.status.value}) ===")
    for result in report.checks:
        verdict = result.verdict.value
        if result.overridden_by_human:
            verdict += f" (overridden; LLM said {result.original_verdict.value})"
        print(f"\n[{result.check}] {verdict}")
        print(f"  monetization: {result.monetization} ({result.monetization_note})"
              f"   requested: {'yes' if result.intended_monetization else 'no'}")
        if result.model_verdict:
            print(f"  (model said verdict: {result.model_verdict.value})")
        for condition in result.monetization_conditions:
            print(f"  monetization condition: {condition}")
        if result.original_monetization:
            print(f"  (model said monetization: {result.original_monetization})")
        for obligation in result.obligations:
            print(f"  obligation: {obligation}")
        print(f"  reasoning: {result.reasoning}")
        for e in result.evidence:
            print(f"  evidence: {e.source} | {e.file} | as_of {e.as_of} | {e.url}")
            print(f"            \"{e.quote}\"")
    if report.policy_as_of:
        print("\npolicy snapshots used (as_of):")
        for file, as_of in report.policy_as_of.items():
            print(f"  {file}: {as_of}")
    for error in report.errors:
        print(f"\nerror: {error}")
    print_usage(report)
    if report.reviewed_at:
        print(f"\nreviewed_at: {report.reviewed_at:%Y-%m-%d %H:%M:%S} UTC")
    if report.reviewer_comment:
        print(f"reviewer comment: {report.reviewer_comment}")
    print(f"\n{report.disclaimer}")


def format_cost(cost: float | None) -> str:
    return f"${cost:.4f}" if cost is not None else "n/a (not reported by OpenRouter)"


def print_usage(report: Report) -> None:
    if not report.usage:
        return
    print(f"\nusage: {report.total_tokens_in} tokens in, {report.total_tokens_out} out, "
          f"cost {format_cost(report.total_cost_usd)}"
          + ("" if report.cost_complete else " (incomplete: some nodes reported no cost)"))
    for u in report.usage:
        print(f"  {u.node}: {u.tokens_in} in, {u.tokens_out} out, "
              f"{format_cost(u.cost_usd)}, {u.duration_s:.1f}s")


def ask_decision() -> dict:
    """Ask approve/reject until the answer is valid (no default)."""
    while True:
        answer = input("\nApprove or reject this report? [a/r]: ").strip().lower()
        if answer in ANSWERS:
            break
        print("Please type 'a' (approve) or 'r' (reject).")
    if ANSWERS[answer] is ReviewAction.REJECT:  # a reject needs a reason
        comment = ""
        while not comment:
            comment = input("Reason for rejecting (required): ").strip()
    else:
        comment = input("Comment (optional, Enter to skip): ").strip() or None
    return ReviewDecision(action=ANSWERS[answer], comment=comment).model_dump(mode="json")


async def run(thread_id: str, case: EvalCase | None) -> None:
    """Start a new run (case given) or continue the thread from its last checkpoint (None)."""
    config = run_config(thread_id)
    print(f"thread_id: {thread_id}   (resume with: --resume {thread_id})")
    async with build_graph() as graph:
        if case is not None:
            state = await graph.ainvoke(initial_state(case.input), **run_kwargs(thread_id))
        else:
            snapshot = await graph.aget_state(config)
            if not snapshot.values:
                raise SystemExit(f"No checkpoint for thread {thread_id!r}: nothing to resume.")
            if not snapshot.next:
                print("This run is already finished.")
                print_report(snapshot.values["report"])
                return
            print(f"Resuming at: {', '.join(snapshot.next)}")
            state = await graph.ainvoke(None, **run_kwargs(thread_id))
        while interrupts := state.get("__interrupt__"):
            payload = interrupts[0].value
            if payload.get("error"):
                print(f"\nreview error: {payload['error']}")
            print_report(Report.model_validate(payload["report"]))
            try:
                decision = await asyncio.to_thread(ask_decision)
            except (EOFError, KeyboardInterrupt):
                print(f"\nNo decision given; the run stays paused. thread_id: {thread_id}")
                return
            state = await graph.ainvoke(Command(resume=decision), **run_kwargs(thread_id))
    print_report(state["report"])
    print(f"\nthread_id: {thread_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path, nargs="?", help="path to an evals/cases/*.json file")
    parser.add_argument("--resume", metavar="THREAD_ID", help="continue this interrupted run")
    args = parser.parse_args()
    if (args.case is None) == (args.resume is None):
        parser.error("give either a case file or --resume THREAD_ID")
    case = None
    if args.case is not None:
        case = EvalCase.model_validate_json(args.case.read_text(encoding="utf-8"))
        thread_id = f"{case.id}-{datetime.now(UTC):%Y%m%dT%H%M%S}"
    else:
        thread_id = args.resume
    build_index()  # no-op when the policies are unchanged
    try:
        asyncio.run(run(thread_id, case))
    except KeyboardInterrupt:
        print(f"\nInterrupted. Continue with: --resume {thread_id}")


if __name__ == "__main__":
    main()
