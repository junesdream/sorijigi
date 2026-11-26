"""Run labeled cases through the graph and compare verdicts.

Only checks the graph produced are compared (license + each selected platform).
Each run stops at the human-review interrupt; findings are scored from that paused state and
the run is not resumed.
Run from backend/:
  uv run python evals/run_cases.py [--case <id>] [--confirmed-only] [--verbose] [--runs N]

Verdict accuracy and monetization_accuracy are reported separately. Draft monetization labels
are scored too, unless --confirmed-only is set.
--verbose prints, per check, the full finding and the sources the search tool returned.
--runs N runs every case N times and reports mean/min/max per metric plus per-check agreement.
"""

import argparse
import asyncio
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from langchain_core.callbacks import AsyncCallbackHandler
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
    run: int = 0  # index of the repetition (--runs)
    # check name -> policy files returned by search_policy calls (only filled with --verbose)
    sources: dict[str, list[str]] = field(default_factory=dict)


class SearchSourceRecorder(AsyncCallbackHandler):
    """Records which policy files each check's search_policy calls returned."""

    def __init__(self) -> None:
        self.sources: dict[str, list[str]] = {}
        self._check_by_run: dict[object, str] = {}

    async def on_tool_start(self, serialized, input_str, *, run_id, metadata=None, **kwargs):
        if (serialized or {}).get("name") != "search_policy":
            return
        # The tool runs in the check's inner agent; the outer node is the first namespace part.
        namespace = (metadata or {}).get("langgraph_checkpoint_ns", "")
        node = namespace.split("|")[0].split(":")[0]
        self._check_by_run[run_id] = "license" if node == "license_check" else node

    async def on_tool_end(self, output, *, run_id, **kwargs):
        check = self._check_by_run.pop(run_id, None)
        if check is None:
            return
        text = str(getattr(output, "content", output))
        files = [ln.split(":", 1)[1].strip() for ln in text.splitlines() if ln.startswith("file:")]
        self.sources.setdefault(check, []).extend(files or ["(no result)"])


def load_cases(case_id: str | None) -> list[EvalCase]:
    cases = [
        EvalCase.model_validate_json(path.read_text(encoding="utf-8"))
        for path in sorted(CASES_DIR.glob("*.json"))
    ]
    return [c for c in cases if c.id == case_id] if case_id else cases


def format_verbose(result: CaseResult) -> str:
    lines = []
    for f in result.findings:
        lines += [
            f"  [{f.check}] verdict={f.verdict.value} monetization={f.monetization}",
            f"    monetization_note: {f.monetization_note}",
            f"    reasoning: {f.reasoning[:300]}",
        ]
        lines += [f"    quote [{c.file}]: \"{c.quote}\"" for c in f.citations]
        searched = result.sources.get(str(f.check))
        lines.append(f"    search sources: {', '.join(searched) if searched else '(none)'}")
    return "\n".join(lines)


async def run_case(
    graph: CompiledStateGraph,
    case: EvalCase,
    run_id: str,
    limit: asyncio.Semaphore,
    verbose: bool = False,
    run: int = 0,
    runs: int = 1,
) -> CaseResult:
    async with limit:  # the timeout starts when the case actually runs
        start = time.perf_counter()
        config = {"configurable": {"thread_id": f"eval-{case.id}-{run_id}-{run}"}}
        recorder = SearchSourceRecorder() if verbose else None
        if recorder:
            config["callbacks"] = [recorder]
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
            if recorder:
                result.sources = recorder.sources
        except TimeoutError:
            result = CaseResult(
                case, time.perf_counter() - start, errors=[f"timeout after {CASE_TIMEOUT_S}s"]
            )
        except Exception as exc:  # one broken case must not stop the run
            result = CaseResult(
                case, time.perf_counter() - start, errors=[f"{type(exc).__name__}: {exc}"]
            )
    result.run = run
    verdicts = " ".join(
        f"{f.check}={f.verdict.value}/{f.monetization}" for f in result.findings
    ) or "-"
    label = f"{case.id} #{run + 1}" if runs > 1 else case.id
    print(f"{label} | {verdicts} | {result.seconds:.1f}s", flush=True)
    if verbose:
        print(format_verbose(result), flush=True)
    for error in result.errors:
        print(f"    error: {error}", flush=True)
    return result


def _accuracy_line(name: str, matches: list[bool], note: str = "") -> str:
    hits = sum(matches)
    accuracy = hits / len(matches) if matches else 0.0
    return f"{name}: {hits}/{len(matches)} = {accuracy:.0%}{note}"


def score_rows(
    results: list[CaseResult], confirmed_only: bool
) -> tuple[list[tuple[str, ...]], list[tuple[str, ...]], int]:
    """Verdict rows, monetization rows (id, check, expected, actual, match) and errored cases."""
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
    return rows, money_rows, errored


def print_summary(results: list[CaseResult], total_seconds: float, confirmed_only: bool) -> None:
    rows, money_rows, errored = score_rows(results, confirmed_only)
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


def _percent(rows: list[tuple[str, ...]]) -> float:
    scored = [row[4] == "yes" for row in rows if row[4] != "ERROR"]
    return 100 * sum(scored) / len(scored) if scored else 0.0


def _range_line(name: str, values: list[float]) -> str:
    mean = sum(values) / len(values)
    return f"{name}: mean {mean:.0f}%  min {min(values):.0f}%  max {max(values):.0f}%"


def print_multi_summary(
    results: list[CaseResult], runs: int, total_seconds: float, confirmed_only: bool
) -> None:
    verdict_pct, money_pct = [], []
    for i in range(runs):
        rows, money_rows, _ = score_rows([r for r in results if r.run == i], confirmed_only)
        verdict_pct.append(_percent(rows))
        money_pct.append(_percent(money_rows))
    print(f"\nOver {runs} runs (per-run values: verdict "
          f"{', '.join(f'{v:.0f}%' for v in verdict_pct)}; monetization "
          f"{', '.join(f'{v:.0f}%' for v in money_pct)})")
    print(_range_line("verdict accuracy", verdict_pct))
    print(_range_line("monetization accuracy", money_pct))

    answers: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for result in results:
        for f in result.findings:
            answers[(result.case.id, str(f.check), "verdict")].append(f.verdict.value)
            answers[(result.case.id, str(f.check), "monetization")].append(f.monetization)

    def agreement(values: list[str]) -> float:  # share of runs that gave the majority answer
        return Counter(values).most_common(1)[0][1] / len(values)

    print("\nid | check | verdict agreement | monetization agreement")
    unstable = []
    for case_id, check in sorted({(k[0], k[1]) for k in answers}):
        v, m = answers[(case_id, check, "verdict")], answers[(case_id, check, "monetization")]
        print(f"{case_id} | {check} | {agreement(v):.0%} | {agreement(m):.0%}")
        for metric, values in (("verdict", v), ("monetization", m)):
            if agreement(values) < 1:
                counts = ", ".join(f"{a}×{n}" for a, n in Counter(values).most_common())
                unstable.append(f"{case_id} | {check} | {metric} | {counts}")
    print(f"\nUnstable checks (agreement < 100%): {len(unstable)}")
    for line in unstable:
        print(f"  {line}")
    print(f"total time: {total_seconds:.1f}s")


async def main(
    case_id: str | None, confirmed_only: bool, verbose: bool = False, runs: int = 1
) -> None:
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
    results = await asyncio.gather(
        *(
            run_case(graph, c, run_id, limit, verbose, run, runs)
            for run in range(runs)
            for c in cases
        )
    )
    total = time.perf_counter() - start
    if runs == 1:
        print_summary(results, total, confirmed_only)
    else:
        print_multi_summary(results, runs, total, confirmed_only)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", help="run only the case with this id")
    parser.add_argument(
        "--confirmed-only",
        action="store_true",
        help="score monetization only against labels with status 'confirmed'",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="print verdict, monetization, reasoning, quotes and searched sources per check",
    )
    parser.add_argument(
        "--runs", type=int, default=1, help="run every case N times (mean/min/max, agreement)"
    )
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    asyncio.run(main(args.case, args.confirmed_only, args.verbose, args.runs))
