"""Harness against a simple loop under the same faults (run by hand; real API calls).

Harness = the graph with SQLite checkpoints, node retry and call retry; after the crash it
RESUMES (resume_eval.check_case). Simple loop = the same checks one after the other, no
checkpointer, no retry; after the crash it starts again from the first check.
Faults (identical for both, cases with at least 3 checks as in resume_eval); --faults picks them:
  crash       the run is cancelled while the 3rd check runs (after checks 1 and 2 finished).
              Only the checkpoint effect shows (cost, repeated checks): the simple loop keeps
              its call retries here, so the arms differ only in checkpoint and resume.
  crash+tool  (default) the crash plus one transient tool error (connection error on the first
              search) in the 3rd check's run after the crash, i.e. the resumed node or the
              restarted loop. The simple loop has no retry, so the retry effect shows too.
Metrics per arm: completion (every check has a finding and none was stopped or failed), cost,
repeated checks (check runs beyond the first), time. Run from backend/:
  uv run python evals/baseline_eval.py [--case <id>] [--cancel-delay SECONDS] [--db PATH]
                                       [--faults crash|crash+tool] [--output <file.json>]
"""

import argparse
import asyncio
import json
import time
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from pathlib import Path

import httpx
import openai
from langchain_core.tracers.context import register_configure_hook
from resume_eval import check_case, node_order
from run_cases import case_timeout_s, load_cases

from music_rights_agent.config import get_settings
from music_rights_agent.graph import agent
from music_rights_agent.graph.nodes import license as license_node
from music_rights_agent.graph.nodes import platform as platform_node
from music_rights_agent.graph.nodes.license import license_check
from music_rights_agent.graph.nodes.platform import make_platform_node
from music_rights_agent.graph.usage import UsageRecorder
from music_rights_agent.rag import retriever
from music_rights_agent.rag.ingest import build_index
from music_rights_agent.schemas.eval import EvalCase
from music_rights_agent.schemas.track import Platform


@dataclass
class Faults:
    """The fault plan of one arm and one case, and what happened."""

    third: str  # the node that is running when the crash comes, and that gets the tool error
    tool_error: bool = True  # also inject the transient tool error (--faults crash+tool)
    executions: Counter = field(default_factory=Counter)  # check runs per node (retries too)
    fired: bool = False  # the transient tool error was raised

    @property
    def repeated(self) -> int:
        return sum(n - 1 for n in self.executions.values() if n > 1)


ARMED: ContextVar[Faults | None] = ContextVar("baseline_transient_armed", default=None)

# The simple arm's usage recorder reaches every model call as a callback through its own context
# variable (the hook way of graph/usage.py), so run_check's own record_usage() cannot hide it.
# Not through var_child_runnable_config: a config without the graph's keys breaks get_runtime()
# in run_check's error path (KeyError: 'configurable'); outside a graph there must be none.
ARM_USAGE: ContextVar[UsageRecorder | None] = ContextVar("baseline_arm_usage", default=None)
register_configure_hook(ARM_USAGE, inheritable=True)


def transient_error() -> Exception:
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
    return openai.APIConnectionError(request=request)  # is_transient(...) is True


def counting(original: Callable, faults: Faults) -> Callable:
    """run_check that counts the runs per node and, with faults.tool_error, arms the transient
    tool error for the 3rd node's run after the crash (its 2nd run)."""

    async def run_check(check, sources, track):
        node = "license_check" if check == "license" else str(check)
        faults.executions[node] += 1
        after_crash = node == faults.third and faults.executions[node] >= 2
        token = ARMED.set(faults if after_crash and faults.tool_error else None)
        try:
            return await original(check, sources, track)
        finally:
            ARMED.reset(token)

    return run_check


def failing_once(original: Callable) -> Callable:
    """search_policy that raises one transient error while a check run is armed."""

    def search(query, sources, k=None):
        faults = ARMED.get()
        if faults is not None and not faults.fired:
            faults.fired = True
            raise transient_error()
        return original(query, sources, k)

    return search


@contextmanager
def inject(faults: Faults) -> Iterator[None]:
    saved = (license_node.run_check, platform_node.run_check, retriever.search_policy)
    counted = counting(agent.run_check, faults)
    license_node.run_check = platform_node.run_check = counted
    retriever.search_policy = failing_once(saved[2])
    try:
        yield
    finally:
        license_node.run_check, platform_node.run_check, retriever.search_policy = saved


@contextmanager
def without_retries() -> Iterator[None]:
    """The simple loop's agent has no call retry (the node retry only exists in the graph)."""
    settings = get_settings()
    saved = settings.max_retries
    settings.max_retries = 0
    agent._check_agent.cache_clear()
    agent._fixed_agent.cache_clear()
    try:
        yield
    finally:
        settings.max_retries = saved
        agent._check_agent.cache_clear()
        agent._fixed_agent.cache_clear()


def simple_arm_settings(tool_error: bool) -> AbstractContextManager[None]:
    """Without the tool error the simple loop keeps its call retries, so that the arms differ
    only in checkpoint and resume; with it, the loop has no retry (the retry effect)."""
    return without_retries() if tool_error else nullcontext()


@dataclass
class ArmResult:
    arm: str  # "harness" or "simple"
    case_id: str
    completed: bool | None = None  # None = not tested (the crash did not hit the 3rd check)
    cost_usd: float | None = None  # lower bound: a cancelled in-flight call reports no cost
    repeated: int = 0
    seconds: float = 0.0
    errors: list[str] = field(default_factory=list)
    note: str = ""


def node_functions(case: EvalCase) -> list[tuple[str, Callable]]:
    return [
        (name, license_check if name == "license_check" else make_platform_node(Platform(name)))
        for name in node_order(case)
    ]


async def attempt(case: EvalCase, on_start: Callable[[int], None] | None = None):
    """One pass of the simple loop: the checks in order, no checkpoint, no retry."""
    state = {"track": case.input}
    findings, errors = [], []
    for i, (_, function) in enumerate(node_functions(case)):
        if on_start:
            on_start(i)
        update = await function(state)
        findings += update.get("findings", [])
        errors += update.get("errors", [])
    return findings, errors


async def run_simple(case: EvalCase, delay: float, tool_error: bool = True) -> ArmResult:
    """Crash while the 3rd check runs, then start again from the first check."""
    faults = Faults(node_order(case)[2], tool_error)
    result = ArmResult("simple", case.id)
    third_started = asyncio.Event()
    # Like the harness (resume_eval): the recorder sees every model call that completed, also
    # those of the cancelled check (see ARM_USAGE).
    recorder = UsageRecorder()
    token = ARM_USAGE.set(recorder)
    start = time.perf_counter()
    try:
        with inject(faults):
            crashing = asyncio.create_task(
                attempt(case, lambda i: third_started.set() if i == 2 else None)
            )
            reached = asyncio.create_task(third_started.wait())
            await asyncio.wait({crashing, reached}, timeout=case_timeout_s(case),
                               return_when=asyncio.FIRST_COMPLETED)
            if third_started.is_set():
                await asyncio.sleep(delay)  # as in resume_eval: let the 3rd check get going
            crashing.cancel()
            reached.cancel()
            await asyncio.gather(crashing, reached, return_exceptions=True)
            if not third_started.is_set():
                result.note = f"crash did not hit the 3rd check ({faults.third}); not tested"
                return result
            findings, errors = await asyncio.wait_for(attempt(case), case_timeout_s(case))
    finally:
        ARM_USAGE.reset(token)
    result.seconds = time.perf_counter() - start
    checks = {str(f.check) for f in findings}
    result.completed = checks == set(case.expected) and not errors
    result.errors, result.repeated = errors, faults.repeated
    result.cost_usd = recorder.known_cost_usd  # both passes; a cancelled in-flight call is missing
    return result


async def run_harness(
    case: EvalCase, db: Path, delay: float, tool_error: bool = True
) -> ArmResult:
    """The graph with checkpoints and retry; resume after the crash (resume_eval.check_case)."""
    faults = Faults(node_order(case)[2], tool_error)
    with inject(faults):
        resumed = await check_case(case, db, delay)
    result = ArmResult("harness", case.id, seconds=resumed.seconds, note=resumed.note)
    if resumed.ok is not None:
        result.completed = resumed.ok and not resumed.errors
    result.errors, result.repeated = resumed.errors, faults.repeated
    result.cost_usd = resumed.total_cost
    return result


def summarize(results: list[ArmResult]) -> dict[str, dict]:
    summary = {}
    for arm in ("harness", "simple"):
        tested = [r for r in results if r.arm == arm and r.completed is not None]
        done = sum(bool(r.completed) for r in tested)
        summary[arm] = {
            "cases": len(tested), "completed": done,
            "completion_pct": round(100 * done / len(tested), 1) if tested else 0.0,
            "cost_usd": round(sum(r.cost_usd or 0.0 for r in tested), 6),
            "cost_unknown": sum(r.cost_usd is None for r in tested),
            "repeated_checks": sum(r.repeated for r in tested),
            "seconds": round(sum(r.seconds for r in tested), 1),
        }
    return summary


def print_report(results: list[ArmResult], summary: dict[str, dict]) -> None:
    print("\narm | case | completed | repeated checks | cost | time | errors")
    for r in sorted(results, key=lambda r: (r.case_id, r.arm)):
        done = "not tested" if r.completed is None else "yes" if r.completed else "NO"
        cost = f"${r.cost_usd:.4f}" if r.cost_usd is not None else "n/a"
        print(f"{r.arm} | {r.case_id} | {done} | {r.repeated} | {cost} | {r.seconds:.1f}s | "
              f"{'; '.join(e[:80] for e in r.errors) or r.note or '-'}")
    for arm, s in summary.items():
        print(f"{arm}: completion {s['completed']}/{s['cases']} = {s['completion_pct']}% | "
              f"repeated checks {s['repeated_checks']} | cost ${s['cost_usd']:.4f} (lower bound)"
              f" | time {s['seconds']}s")


FAULT_MODES = ("crash", "crash+tool")


async def main(
    case_id: str | None, delay: float, db: Path, output: Path | None, faults: str = "crash+tool"
) -> None:
    tool_error = faults == "crash+tool"
    cases = [c for c in load_cases(case_id) if len(c.expected) >= 3]
    if not cases:
        raise SystemExit("no case with at least 3 checks selected")
    print(f"faults: {faults}", flush=True)
    build_index()
    for suffix in ("", "-wal", "-shm"):
        Path(f"{db}{suffix}").unlink(missing_ok=True)
    results = []

    async def guarded(arm: str, case: EvalCase, run: Callable) -> ArmResult:
        try:
            return await run()
        except Exception as exc:  # report and continue with the next case
            return ArmResult(arm, case.id, completed=False, note=f"{type(exc).__name__}: {exc}")

    for case in cases:
        results.append(
            await guarded("harness", case, lambda c=case: run_harness(c, db, delay, tool_error))
        )
    with simple_arm_settings(tool_error):
        for case in cases:
            results.append(
                await guarded("simple", case, lambda c=case: run_simple(c, delay, tool_error))
            )
    summary = summarize(results)
    print_report(results, summary)
    if output:
        payload = {"faults": faults, "summary": summary, "results": [asdict(r) for r in results]}
        output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", "utf-8")
        print(f"result written to {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", help="run only the case with this id")
    parser.add_argument("--cancel-delay", type=float, default=3.0,
                        help="seconds after the 3rd check started before the crash (default 3)")
    parser.add_argument("--db", type=Path, default=get_settings().data_dir / "baseline_eval.db",
                        help="SQLite checkpoint file of the harness arm (deleted at start)")
    parser.add_argument("--faults", choices=FAULT_MODES, default="crash+tool",
                        help="crash: checkpoint effect only; crash+tool: also one transient tool "
                             "error, so the retry effect shows too (default)")
    parser.add_argument("--output", type=Path, help="also write the result as JSON")
    args = parser.parse_args()
    asyncio.run(main(args.case, args.cancel_delay, args.db, args.output, args.faults))
