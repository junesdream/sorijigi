"""Run labeled cases through the graph and compare verdicts.

Only checks the graph produced are compared (license + each selected platform).
Each run stops at the human-review interrupt; findings are scored from that paused state and
the run is not resumed.
Run from backend/:
  uv run python evals/run_cases.py [--case <id>] [--confirmed-only] [--verbose] [--runs N]
      [--model <id>] [--output <file.json>] [--retrieval agent|fixed] [--provider <name>]

Verdict accuracy and monetization_accuracy are reported separately. Draft monetization labels
are scored too, unless --confirmed-only is set.
--verbose prints, per check, the full finding and every search_policy call: the agent's query and
the chunks it returned (file::section and relevance).
--runs N runs every case N times and reports mean/min/max per metric plus per-check agreement.
--model overrides AGENT_MODEL for this run (any OpenRouter model id). The model name is printed
in the summary and, with --output, written to the JSON result file. That file also holds the
full text of every finding (verdict, notes, quotes, required actions), which evals/judge.py reads.
--retrieval overrides RETRIEVAL_MODE: agent (default) = the model writes its own search queries;
fixed = two fixed queries per check, chunks in the prompt, one call without a tool. The mode is
reported next to the model.
--provider anthropic calls the Anthropic API directly (needs ANTHROPIC_API_KEY; --model is then an
Anthropic id such as claude-sonnet-5-5, not an OpenRouter id). The embeddings stay on OpenRouter.
The Anthropic API reports tokens but no cost: the summary shows the token totals and the cost as
n/a (never estimated). The live app is not affected; the provider is set for this run only.
--exclusions <sidecar> leaves the labels it marks ambiguous out of the scores and lists them.
--rerank / --rewrite / --chunking pick a retrieval variant, --search-log writes every search's
chunks, --output also writes <output>.manifest/, --cases-dir picks other cases (the held-out set
needs evals/freeze.py first). See docs/evaluation/retrieval_experiment_plan.md.
"""

import argparse
import asyncio
import time
from datetime import UTC, datetime
from pathlib import Path

from e2e_artifacts import add_artifact_arguments, resolve_cases_dir, write_artifacts
from exclusions import add_exclusion_argument, load_exclusions
from experiment_flags import add_variant_arguments, apply_variant
from langchain_core.callbacks import AsyncCallbackHandler
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph.state import CompiledStateGraph
from reporting import (
    CaseResult,
    format_verbose,
    print_multi_summary,
    print_summary,
    write_json,
)
from search_calls import SearchCall, parse_chunks, query_of

from music_rights_agent.config import get_settings
from music_rights_agent.graph.builder import REVIEW_NODE, build_workflow, run_config
from music_rights_agent.graph.fixed_search import EVENT_NAME as FIXED_SEARCH_EVENT
from music_rights_agent.graph.nodes.license import TOOLS_WITH_TERMS
from music_rights_agent.graph.retry import NODE_MAX_ATTEMPTS
from music_rights_agent.rag.ingest import build_index
from music_rights_agent.rag.trace import capture_searches
from music_rights_agent.schemas.eval import EvalCase
from music_rights_agent.schemas.retrieval import SearchTrace
from music_rights_agent.storage.checkpoints import make_serde

CASES_DIR = Path(__file__).parent / "cases"
CONCURRENCY = 3


def case_timeout_s(case: EvalCase) -> float:
    """Worst case for one case: every selected check uses all attempts, each up to the node limit.

    Selected checks = the target platforms plus the license check (only for tools with terms)."""
    settings = get_settings()
    checks = len(case.input.target_platforms) + (case.input.ai_tool in TOOLS_WITH_TERMS)
    attempts = max(settings.max_retries + 1, NODE_MAX_ATTEMPTS)
    return checks * settings.node_timeout_s * attempts


class SearchRecorder(AsyncCallbackHandler):
    """Records every search of each check: the query and the chunks it returned (file, section,
    relevance). Agent mode: the search_policy tool calls. Fixed mode: the fixed_search events."""

    def __init__(self) -> None:
        self.searches: dict[str, list[SearchCall]] = {}
        self._check_by_run: dict[object, str] = {}
        self._open: dict[object, SearchCall] = {}

    async def on_tool_start(self, serialized, input_str, *, run_id, metadata=None, **kwargs):
        if (serialized or {}).get("name") != "search_policy":
            return
        # The tool runs in the check's inner agent; the outer node is the first namespace part.
        check = self._check_of(metadata)
        self._check_by_run[run_id] = check
        call = SearchCall(query_of(str(input_str), kwargs.get("inputs")))
        self.searches.setdefault(check, []).append(call)
        self._open[run_id] = call

    @staticmethod
    def _check_of(metadata) -> str:
        namespace = (metadata or {}).get("langgraph_checkpoint_ns", "")
        node = namespace.split("|")[0].split(":")[0]
        return "license" if node == "license_check" else node

    async def on_custom_event(self, name, data, *, run_id, metadata=None, **kwargs):
        if name != FIXED_SEARCH_EVENT:
            return
        call = SearchCall(data["query"], list(data["chunks"]))
        self.searches.setdefault(self._check_of(metadata), []).append(call)

    async def on_tool_end(self, output, *, run_id, **kwargs):
        self._check_by_run.pop(run_id, None)
        call = self._open.pop(run_id, None)
        if call is not None:
            call.chunks = parse_chunks(str(getattr(output, "content", output)))


def load_cases(case_id: str | None, cases_dir: Path = CASES_DIR) -> list[EvalCase]:
    cases = [
        EvalCase.model_validate_json(path.read_text(encoding="utf-8"))
        for path in sorted(cases_dir.glob("*.json"))
    ]
    return [c for c in cases if c.id == case_id] if case_id else cases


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
        config = run_config(f"eval-{case.id}-{run_id}-{run}")
        timeout = case_timeout_s(case)
        recorder = SearchRecorder() if verbose else None
        if recorder:
            config["callbacks"] = [recorder]
        traces: list[SearchTrace] = []  # what every search did (rag/trace.py)
        try:
            with capture_searches(traces):
                await asyncio.wait_for(
                    graph.ainvoke({"track": case.input}, config=config), timeout
                )
            paused = await graph.aget_state(config)
            errors = list(paused.values.get("errors", []))
            if paused.next != (REVIEW_NODE,):
                errors.append(f"expected a pause at {REVIEW_NODE}, graph is at {paused.next}")
            result = CaseResult(
                case, time.perf_counter() - start, paused.values.get("findings", []), errors
            )
            result.usage = paused.values.get("usage", [])
            if recorder:
                result.searches = recorder.searches
        except TimeoutError:
            seconds = time.perf_counter() - start
            result = CaseResult(case, seconds, errors=[f"timeout after {timeout:g}s"])
        except Exception as exc:  # one broken case must not stop the run
            seconds = time.perf_counter() - start
            result = CaseResult(case, seconds, errors=[f"{type(exc).__name__}: {exc}"])
    result.run = run
    result.traces = traces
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


async def main(
    case_id: str | None,
    confirmed_only: bool,
    verbose: bool = False,
    runs: int = 1,
    model: str | None = None,
    output: Path | None = None,
    retrieval: str | None = None,
    provider: str | None = None,
    options: argparse.Namespace | None = None,
) -> None:
    """`options`: the variant flags, --cases-dir, --search-log and --note (all optional)."""
    options = options or argparse.Namespace(cases_dir=None, search_log=None, note=None)
    settings = get_settings()
    apply_variant(settings, options)  # RERANK / REWRITE / CHUNKING for this run only
    if provider:
        settings.agent_provider = provider  # before the first get_llm() call builds the client
    if model:
        settings.agent_model = model  # before the first get_llm() call builds the client
    try:
        settings.require_provider_key()
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if settings.agent_provider == "anthropic" and "/" in settings.agent_model:
        raise SystemExit(
            f"{settings.agent_model!r} is an OpenRouter id; pass an Anthropic id with --model "
            "(for example claude-sonnet-5-5)"
        )
    if retrieval:
        settings.retrieval_mode = retrieval  # read per check, so this is in time
    print(
        f"model: {settings.agent_model} | provider: {settings.agent_provider} | "
        f"retrieval: {settings.retrieval_mode}",
        flush=True,
    )
    cases_dir, heldout = resolve_cases_dir(options.cases_dir, CASES_DIR)
    cases = load_cases(case_id, cases_dir)
    if not cases:
        raise SystemExit(f"no case with id {case_id!r} in {cases_dir}")
    build_index()  # no-op when the policies are unchanged
    started = datetime.now(UTC)
    run_id = f"{started:%Y%m%dT%H%M%S}"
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
    skip = load_exclusions(getattr(options, "exclusions", None))  # ambiguous labels: not scored
    shown = (settings.agent_model, settings.retrieval_mode, skip)
    if runs == 1:
        print_summary(results, total, confirmed_only, *shown)
    else:
        print_multi_summary(results, runs, total, confirmed_only, *shown)
    if output:
        write_json(
            output,
            results,
            model=settings.agent_model,
            retrieval=settings.retrieval_mode,
            runs=runs,
            total_seconds=total,
            confirmed_only=confirmed_only,
            exclusions=skip,
        )
        print(f"result written to {output}")
    manifest = write_artifacts(
        results, started=started, total_seconds=total, runs=runs, concurrency=CONCURRENCY,
        cases_dir=cases_dir, frozen=heldout, output=output,
        search_log=options.search_log, note=options.note,
    )
    if manifest:
        print(f"manifest written to {manifest}")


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
        help="print verdict, monetization, reasoning, quotes, search queries and chunks per check",
    )
    parser.add_argument(
        "--runs", type=int, default=1, help="run every case N times (mean/min/max, agreement)"
    )
    parser.add_argument(
        "--model",
        help="model id of the provider (OpenRouter or Anthropic id); overrides AGENT_MODEL",
    )
    parser.add_argument(
        "--provider",
        choices=["openrouter", "anthropic"],
        help="overrides AGENT_PROVIDER: anthropic = direct Anthropic API (tokens, no cost)",
    )
    parser.add_argument("--output", type=Path, help="also write the result as JSON to this file")
    parser.add_argument(
        "--retrieval",
        choices=["agent", "fixed"],
        help="overrides RETRIEVAL_MODE: agent = own queries via tool, fixed = two fixed queries",
    )
    add_variant_arguments(parser)
    add_artifact_arguments(parser)
    add_exclusion_argument(parser)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    asyncio.run(
        main(
            args.case, args.confirmed_only, args.verbose, args.runs, args.model, args.output,
            args.retrieval, args.provider, args,
        )
    )
