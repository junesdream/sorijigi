"""Live resume check (run by hand; makes real API calls, like run_cases.py).

For every eval case with at least 3 checks: start the run on a SQLite checkpoint file, cancel the
task while the 3rd node is running, then resume in a NEW connection and a NEW graph instance.
Expected: only the interrupted node runs twice, no finding is duplicated, the run ends at the
human-review pause. Run from backend/:
  uv run python evals/resume_eval.py [--case <id>] [--cancel-delay SECONDS] [--db PATH]
"""

import argparse
import asyncio
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from run_cases import case_timeout_s, load_cases

from music_rights_agent.config import get_settings
from music_rights_agent.graph.builder import DURABILITY, REVIEW_NODE, build_graph, run_config
from music_rights_agent.graph.routing import PLATFORM_ORDER
from music_rights_agent.graph.usage import UsageRecorder
from music_rights_agent.rag.ingest import build_index
from music_rights_agent.schemas.eval import EvalCase


@dataclass
class ResumeResult:
    case_id: str
    cancelled_in: str = "-"
    ok: bool | None = None  # None = not tested (the cancel did not hit the 3rd node)
    twice: list[str] = field(default_factory=list)
    duplicates: int = 0
    partial_cost: float | None = 0.0  # cost of the completed calls of the aborted node
    total_cost: float | None = 0.0
    seconds: float = 0.0
    note: str = ""
    errors: list[str] = field(default_factory=list)  # errors of the finished run (stopped checks)


def node_order(case: EvalCase) -> list[str]:
    selected = case.input.target_platforms
    return ["license_check", *(p.value for p in PLATFORM_ORDER if p in selected)]


async def drive(graph, input_, config, counts: Counter, on_task=None) -> None:
    """Stream the run (debug mode shows task starts) and count how often each node starts."""
    stream = graph.astream(input_, config, stream_mode="debug", durability=DURABILITY)
    async for event in stream:
        if event["type"] == "task":
            name = event["payload"]["name"]
            counts[name] += 1
            if on_task:
                on_task(name)


async def run_and_cancel(case, config, db, third, delay, counts, recorder) -> None:
    third_started = asyncio.Event()
    on_task = lambda name: third_started.set() if name == third else None  # noqa: E731
    async with build_graph(db) as graph:
        first_run_config = {**config, "callbacks": [recorder]}
        run = asyncio.create_task(
            drive(graph, {"track": case.input}, first_run_config, counts, on_task)
        )
        reached = asyncio.create_task(third_started.wait())
        await asyncio.wait(
            {run, reached}, timeout=case_timeout_s(case), return_when=asyncio.FIRST_COMPLETED
        )
        if third_started.is_set():
            await asyncio.sleep(delay)  # let the 3rd node get going (search, model calls)
        run.cancel()
        reached.cancel()
        await asyncio.gather(run, reached, return_exceptions=True)


def known_cost(usage) -> float | None:
    """Sum of the node costs; None if any node has no cost from OpenRouter."""
    costs = [u.cost_usd for u in usage]
    return None if any(c is None for c in costs) else sum(costs)


async def check_case(case: EvalCase, db: Path, delay: float) -> ResumeResult:
    result = ResumeResult(case.id)
    nodes = node_order(case)
    third = nodes[2]
    config = run_config(f"resume-{case.id}-{datetime.now(UTC):%Y%m%dT%H%M%S}")
    counts: Counter[str] = Counter()
    recorder = UsageRecorder()
    start = time.perf_counter()

    await run_and_cancel(case, config, db, third, delay, counts, recorder)

    # "Restart": a new connection and a new compiled graph.
    async with build_graph(db) as graph:
        before = await graph.aget_state(config)
        result.cancelled_in = ", ".join(before.next) or "-"
        if before.next != (third,):
            result.note = f"cancel did not hit the 3rd node ({third}); not tested"
            return result
        await asyncio.wait_for(drive(graph, None, config, counts), case_timeout_s(case))
        after = await graph.aget_state(config)
    result.seconds = time.perf_counter() - start

    result.errors = list(after.values.get("errors", []))
    findings = after.values.get("findings", [])
    checks = [str(f.check) for f in findings]
    result.duplicates = len(checks) - len(set(checks))
    result.twice = sorted(name for name, count in counts.items() if count > 1)
    persisted = known_cost(before.values.get("usage", []))
    final = known_cost(after.values.get("usage", []))
    # The aborted node's usage is not in the state: it is what the recorder saw beyond the
    # nodes that were already saved.
    seen = recorder.known_cost_usd
    # n/a if a node had no cost, or if the recorder did not see calls that are in the state
    result.partial_cost = None if persisted is None or seen < persisted - 1e-9 else seen - persisted
    result.total_cost = None if final is None or result.partial_cost is None else (
        final + result.partial_cost
    )
    result.ok = (
        after.next == (REVIEW_NODE,)
        and result.duplicates == 0
        and set(checks) == set(case.expected)
        and set(result.twice) <= {third}
    )
    return result


def money(value: float | None) -> str:
    return f"${value:.4f}" if value is not None else "n/a"


def print_row(r: ResumeResult) -> None:
    status = "not tested" if r.ok is None else "yes" if r.ok else "NO"
    print(
        f"{r.case_id} | cancelled in: {r.cancelled_in} | resumed ok: {status} | "
        f"nodes run twice: {', '.join(r.twice) or 'none'} | duplicated findings: {r.duplicates} | "
        f"aborted partial cost: {money(r.partial_cost)} | total cost: {money(r.total_cost)} | "
        f"{r.seconds:.1f}s" + (f" | {r.note}" if r.note else ""),
        flush=True,
    )


async def main(case_id: str | None, delay: float, db: Path) -> None:
    cases = [c for c in load_cases(case_id) if len(c.expected) >= 3]
    if not cases:
        raise SystemExit("no case with at least 3 checks selected")
    build_index()  # no-op when the policies are unchanged
    for suffix in ("", "-wal", "-shm"):  # always start with a fresh checkpoint file
        Path(f"{db}{suffix}").unlink(missing_ok=True)
    results = []
    for case in cases:
        try:
            result = await check_case(case, db, delay)
        except Exception as exc:  # report and continue with the next case
            result = ResumeResult(case.id, ok=False, note=f"{type(exc).__name__}: {exc}")
        print_row(result)
        results.append(result)

    tested = [r for r in results if r.ok is not None]
    successes = sum(bool(r.ok) for r in tested)
    rate = f"{successes / len(tested):.0%}" if tested else "n/a"
    print(f"\nresume success rate: {successes}/{len(tested)} = {rate}"
          f" ({len(results) - len(tested)} not tested)")
    print(f"total cost of all cases: {money(sum(r.total_cost or 0 for r in results))}"
          + ("" if all(r.total_cost is not None for r in tested) else " (lower bound)"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", help="run only the case with this id")
    parser.add_argument(
        "--cancel-delay", type=float, default=3.0,
        help="seconds to wait after the 3rd node started before cancelling (default 3)",
    )
    parser.add_argument(
        "--db", type=Path, default=get_settings().data_dir / "resume_eval.db",
        help="SQLite checkpoint file (deleted at start; default data/resume_eval.db)",
    )
    args = parser.parse_args()
    asyncio.run(main(args.case, args.cancel_delay, args.db))
