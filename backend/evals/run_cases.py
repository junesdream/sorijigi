"""Run labeled cases through the graph and compare verdicts.

Only checks the graph produced are compared (license + each selected platform).
Each run stops at the human-review interrupt; findings are scored from that paused state and
the run is not resumed.
Run from backend/:  uv run python evals/run_cases.py [--case <id>] [--confirmed-only]

Verdict accuracy and monetization_accuracy are reported separately. Draft monetization labels
are scored too, unless --confirmed-only is set.
"""

import argparse
import asyncio
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph.state import CompiledStateGraph

from music_rights_agent.graph.builder import REVIEW_NODE, build_workflow
from music_rights_agent.rag.ingest import build_index
from music_rights_agent.schemas.eval import EvalCase
from music_rights_agent.schemas.report import Finding
from music_rights_agent.storage.checkpoints import make_serde

CASES_DIR = Path(__file__).parent / "cases"
CONCURRENCY = 3
CASE_TIMEOUT_S = 180


@dataclass
class CaseResult:
    case: EvalCase
    seconds: float
    findings: list[Finding] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def load_cases(case_id: str | None) -> list[EvalCase]:
    cases = [
        EvalCase.model_validate_json(path.read_text(encoding="utf-8"))
        for path in sorted(CASES_DIR.glob("*.json"))
    ]
    return [c for c in cases if c.id == case_id] if case_id else cases


async def run_case(
    graph: CompiledStateGraph, case: EvalCase, run_id: str, limit: asyncio.Semaphore
) -> CaseResult:
    async with limit:  # the timeout starts when the case actually runs
        start = time.perf_counter()
        config = {"configurable": {"thread_id": f"eval-{case.id}-{run_id}"}}
        try:
            await asyncio.wait_for(
                graph.ainvoke({"track": case.input}, config=config), CASE_TIMEOUT_S
            )
            paused = await graph.aget_state(config)
            errors = list(paused.values.get("errors", []))
            if paused.next != (REVIEW_NODE,):
                errors.append(f"expected a pause at {REVIEW_NODE}, graph is at {paused.next}")
            result = CaseResult(
                case, time.perf_counter() - start, paused.values.get("findings", []), errors
            )
        except TimeoutError:
            result = CaseResult(
                case, time.perf_counter() - start, errors=[f"timeout after {CASE_TIMEOUT_S}s"]
            )
        except Exception as exc:  # one broken case must not stop the run
            result = CaseResult(
                case, time.perf_counter() - start, errors=[f"{type(exc).__name__}: {exc}"]
            )
    verdicts = " ".join(
        f"{f.check}={f.verdict.value}/{f.monetization}" for f in result.findings
    ) or "-"
    print(f"{case.id} | {verdicts} | {result.seconds:.1f}s", flush=True)
    for error in result.errors:
        print(f"    error: {error}", flush=True)
    return result


def _accuracy_line(name: str, matches: list[bool], note: str = "") -> str:
    hits = sum(matches)
    accuracy = hits / len(matches) if matches else 0.0
    return f"{name}: {hits}/{len(matches)} = {accuracy:.0%}{note}"


def print_summary(results: list[CaseResult], total_seconds: float, confirmed_only: bool) -> None:
    rows: list[tuple[str, str, str, str, str]] = []
    money_rows: list[tuple[str, str, str, str, str]] = []
    errored = 0
    for result in sorted(results, key=lambda r: r.case.id):
        if not result.findings:
            errored += 1
            rows.append((result.case.id, "-", "-", "error", "ERROR"))
            continue
        for finding in result.findings:
            expected = result.case.expected.get(finding.check)
            if expected is None:
                continue
            wanted, actual = expected.verdict.value, finding.verdict.value
            rows.append((result.case.id, str(finding.check), wanted, actual,
                         "yes" if wanted == actual else "NO"))
            label = expected.expected_monetization
            status = expected.monetization_label_status
            if label is None or (confirmed_only and status != "confirmed"):
                continue
            money_rows.append((result.case.id, str(finding.check), f"{label} ({status})",
                               finding.monetization,
                               "yes" if label == finding.monetization else "NO"))

    print("\nid | check | expected | actual | match")
    for row in rows:
        print(" | ".join(row))

    print("\nid | check | expected_monetization | actual | match")
    for row in money_rows:
        print(" | ".join(row))

    compared = [row[4] == "yes" for row in rows if row[4] != "ERROR"]
    errored_note = f" (excludes {errored} errored case(s))" if errored else ""
    print("\n" + _accuracy_line("accuracy", compared, errored_note))
    scope = " (confirmed labels only)" if confirmed_only else " (draft + confirmed labels)"
    print(_accuracy_line("monetization_accuracy", [r[4] == "yes" for r in money_rows], scope))
    print(f"total time: {total_seconds:.1f}s")


async def main(case_id: str | None, confirmed_only: bool) -> None:
    cases = load_cases(case_id)
    if not cases:
        raise SystemExit(f"no case with id {case_id!r} in {CASES_DIR}")
    build_index()  # no-op when the policies are unchanged
    run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%S}"
    limit = asyncio.Semaphore(CONCURRENCY)
    start = time.perf_counter()
    # In-memory checkpointer: paused eval runs are never resumed, so they must not pile up in
    # data/app.db. One shared graph; each case has its own thread_id.
    graph = build_workflow().compile(checkpointer=InMemorySaver(serde=make_serde()))
    results = await asyncio.gather(*(run_case(graph, c, run_id, limit) for c in cases))
    print_summary(results, time.perf_counter() - start, confirmed_only)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", help="run only the case with this id")
    parser.add_argument(
        "--confirmed-only",
        action="store_true",
        help="score monetization only against labels with status 'confirmed'",
    )
    args = parser.parse_args()
    asyncio.run(main(args.case, args.confirmed_only))
