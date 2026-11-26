"""Run labeled cases through the graph and compare verdicts.

Only checks the graph produced are compared (for now: license + youtube_channel).
Run from backend/:  uv run python evals/run_cases.py [--case <id>]
"""

import argparse
import asyncio
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from langgraph.graph.state import CompiledStateGraph

from music_rights_agent.graph.builder import build_graph
from music_rights_agent.rag.ingest import build_index
from music_rights_agent.schemas.eval import EvalCase
from music_rights_agent.schemas.report import Finding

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
            state = await asyncio.wait_for(
                graph.ainvoke({"track": case.input}, config=config), CASE_TIMEOUT_S
            )
            result = CaseResult(
                case, time.perf_counter() - start, state.get("findings", []),
                state.get("errors", []),
            )
        except TimeoutError:
            result = CaseResult(
                case, time.perf_counter() - start, errors=[f"timeout after {CASE_TIMEOUT_S}s"]
            )
        except Exception as exc:  # one broken case must not stop the run
            result = CaseResult(
                case, time.perf_counter() - start, errors=[f"{type(exc).__name__}: {exc}"]
            )
    verdicts = " ".join(f"{f.check}={f.verdict.value}" for f in result.findings) or "-"
    print(f"{case.id} | {verdicts} | {result.seconds:.1f}s", flush=True)
    for error in result.errors:
        print(f"    error: {error}", flush=True)
    return result


def print_summary(results: list[CaseResult], total_seconds: float) -> None:
    rows: list[tuple[str, str, str, str, str]] = []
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

    print("\nid | check | expected | actual | match")
    for row in rows:
        print(" | ".join(row))
    compared = [row for row in rows if row[4] != "ERROR"]
    hits = sum(row[4] == "yes" for row in compared)
    accuracy = hits / len(compared) if compared else 0.0
    print(f"\naccuracy: {hits}/{len(compared)} = {accuracy:.0%}"
          + (f" (excludes {errored} errored case(s))" if errored else ""))
    print(f"total time: {total_seconds:.1f}s")


async def main(case_id: str | None) -> None:
    cases = load_cases(case_id)
    if not cases:
        raise SystemExit(f"no case with id {case_id!r} in {CASES_DIR}")
    build_index()  # no-op when the policies are unchanged
    run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%S}"
    limit = asyncio.Semaphore(CONCURRENCY)
    start = time.perf_counter()
    # One compiled graph and one checkpointer for all cases: AsyncSqliteSaver serializes every
    # read/write on its single connection with an asyncio.Lock, so concurrent runs never lock.
    async with build_graph() as graph:
        results = await asyncio.gather(*(run_case(graph, c, run_id, limit) for c in cases))
    print_summary(results, time.perf_counter() - start)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", help="run only the case with this id")
    asyncio.run(main(parser.parse_args().case))
