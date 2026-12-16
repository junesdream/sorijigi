"""What an end-to-end run (`run_cases.py`) writes besides the result file: the retrieved-chunk
log and the run manifest (plan section 7). No model calls."""

import argparse
from datetime import UTC, datetime
from pathlib import Path

from freeze import HELDOUT_PATHS, digest, require_frozen
from manifest import (
    agent_info,
    code_info,
    env_info,
    file_ref,
    index_info,
    new_run_id,
    peak_rss_mb,
    plan_ref,
    reranker_info,
    retrieval_info,
    rewriter_info,
    stage_stats,
    variant_id,
    write_manifest,
)
from reporting import CaseResult
from search_log import entries_of, write_search_log

from music_rights_agent.config import get_settings
from music_rights_agent.llm import get_reranker
from music_rights_agent.schemas.experiment import (
    CostInfo,
    DatasetInfo,
    OutcomeInfo,
    RunManifest,
    TimingInfo,
)


def resolve_cases_dir(chosen: Path | None, default: Path) -> tuple[Path, bool]:
    """The cases directory and whether it is the held-out one (which must be frozen first)."""
    directory = chosen or default
    heldout = directory.resolve() == HELDOUT_PATHS["h-e2e"].resolve()
    if heldout:
        require_frozen(["h-e2e"])
    return directory, heldout


def dataset_info(cases_dir: Path, results: list[CaseResult], frozen: bool) -> DatasetInfo:
    sha, n = digest(cases_dir)
    status: dict[str, int] = {}
    for case in {r.case.id: r.case for r in results}.values():
        for check in case.expected.values():
            key = check.monetization_label_status or "none"
            status[key] = status.get(key, 0) + 1
    return DatasetInfo(id=cases_dir.name, path=str(cases_dir), sha256=sha, n=n,
                       label_status=status, frozen=True if frozen else None)


def write_artifacts(
    results: list[CaseResult], *, started: datetime, total_seconds: float, runs: int,
    concurrency: int, cases_dir: Path, frozen: bool, output: Path | None,
    search_log: Path | None, note: str | None,
) -> Path | None:
    """The search log (when asked) and the manifest next to the result file. Returns the
    manifest path, or None when there is no result file to put it next to."""
    settings = get_settings()
    variant = variant_id(settings)
    traces = [t for r in results for t in r.traces]
    files = []
    if search_log:
        entries = [e for r in results for e in entries_of(r.case.id, r.run + 1, r.traces)]
        write_search_log(search_log, variant, settings.chunking, entries)
        files.append(file_ref(search_log))
    if output is None:
        return None
    files.append(file_ref(output))
    usage = [u for r in results for u in r.usage]
    costs = [u.cost_usd for u in usage if u.cost_usd is not None]
    rewrites = [t.rewrite for t in traces if t.rewrite]
    reranks = [t.rerank for t in traces if t.rerank]
    reranker = get_reranker() if settings.rerank == "cross" else None
    stages = {"search": stage_stats([t.timings.search_ms for t in traces])} if traces else {}
    if reranks:
        stages["rerank"] = stage_stats([t.timings.rerank_ms for t in traces if t.rerank])
    if rewrites:
        stages["rewrite"] = stage_stats([t.timings.rewrite_ms for t in traces if t.rewrite])
    errors = [e for r in results for e in r.errors]
    manifest = RunManifest(
        run_id=new_run_id(variant, "e2e"), started_at=started, finished_at=datetime.now(UTC),
        plan=plan_ref(), stage="e2e", variant=variant, note=note, code=code_info(),
        datasets=[dataset_info(cases_dir, results, frozen)], index=index_info(),
        retrieval=retrieval_info([settings.retrieval_mode]),
        reranker=reranker_info(
            reranker.load_seconds if reranker else None,
            sum(r.pairs for r in reranks), sum(r.longer_than_max for r in reranks), reranker,
        ),
        rewriter=rewriter_info(
            None, len(rewrites), 0,
            (sum(r.tokens_in for r in rewrites), sum(r.tokens_out for r in rewrites)),
            sum(1 for r in rewrites if r.error),
        ),
        agent=agent_info(concurrency, runs), env=env_info(),
        timing=TimingInfo(
            wall_seconds=round(total_seconds, 1), stages=stages,
            per_check_seconds=stage_stats([u.duration_s * 1000 for u in usage]) if usage else None,
        ),
        cost=CostInfo(
            total_usd=round(sum(costs), 6), nodes_without_cost=len(usage) - len(costs),
            tokens_in=sum(u.tokens_in for u in usage), tokens_out=sum(u.tokens_out for u in usage),
            peak_rss_mb=peak_rss_mb(),
            note="provider-reported per node (the rewrite calls are part of it); never estimated",
        ),
        outcome=OutcomeInfo(
            files=files, errors=len(errors),
            timeouts=sum(1 for e in errors if e.startswith("timeout")),
            stopped_checks=sum(1 for e in errors if "limit" in e.lower()),
        ),
    )
    return write_manifest_beside(output, manifest)


def write_manifest_beside(output: Path, manifest: RunManifest) -> Path:
    directory = output.parent / f"{output.stem}.manifest"
    return write_manifest(directory, manifest)


def add_artifact_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--cases-dir", type=Path, help="labelled cases (default: evals/cases)")
    parser.add_argument("--search-log", type=Path, help="write the chunks every search returned")
    parser.add_argument("--note", help="free text for the manifest (e.g. 'idle machine')")
