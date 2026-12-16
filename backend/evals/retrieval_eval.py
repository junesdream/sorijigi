"""Retrieval eval: does the expected policy file (and section) appear among the top results?

Question sets (evals/retrieval_cases.py): p1 (10 easy), v2 (20 hard, creator wording), agent (10
queries the check agents wrote); the held-out sets h-ret and h-agent (plan section 2) only after
`evals/freeze.py write`. Two source modes (vector search only):
  filtered    like a check node: the node's sources, its own k (4 for one source, 2 per source for
              several). The sources are the case's `sources` or the `source` of the expected file.
  unfiltered  one search over ALL policy chunks, no source filter, k = 4.
Every search is run through the retrieval pipeline (rag/retriever.py) with candidate depth 20, so
one run gives both views: the node view (the k chunks the agent gets: legacy hit@1 / hit@3) and
the ranked top 20 (MRR, section hits over distinct sections). The variant comes from the settings
RERANK, REWRITE, CHUNKING or the flags of the same name; the defaults are the baseline.

Run from backend/: uv run python evals/retrieval_eval.py
The baseline run with the default sets rewrites evals/results/retrieval_eval.csv (legacy columns,
as before). Every run writes evals/results/runs/<run id>/ (or --output-dir): the rows with the
experiment columns (retrieval_rows.csv), the ranked chunks, and manifest.json.
--control checks that the pipeline with the stages off returns what `search_policy` returns.
--dry-run counts the work and calls nothing. REWRITE=llm calls the model once per search (cost
in the manifest); --rewrite-cache keeps the rewrites so a second scoring is free.
"""

import argparse
import csv
import json
import time
from datetime import UTC, datetime
from pathlib import Path

from experiment_flags import add_variant_arguments, apply_variant, is_baseline
from freeze import require_frozen
from manifest import (
    build_seconds_of,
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
from retrieval_cases import DEV_SETS, HELDOUT_SETS, Case, load_cases, set_path, source_ids
from retrieval_metrics import distinct_sections, hit, pool_sizes, rank_of_any, reciprocal_rank
from retrieval_report import experiment_summary, misses, stratum_summary, summary

from music_rights_agent.config import get_settings
from music_rights_agent.llm import get_reranker
from music_rights_agent.rag.constants import CANDIDATE_DEPTH
from music_rights_agent.rag.ingest import build_index, load_chunks
from music_rights_agent.rag.retriever import RetrievalPipeline, default_k
from music_rights_agent.rag.rewrite import RewriteCache, Rewriter
from music_rights_agent.schemas.experiment import (
    CostInfo,
    DatasetInfo,
    OutcomeInfo,
    RunManifest,
    TimingInfo,
)
from music_rights_agent.schemas.retrieval import Hit, SearchTrace

HERE = Path(__file__).parent
CSV_PATH = HERE / "results" / "retrieval_eval.csv"
RUNS_DIR = HERE / "results" / "runs"
FILTERS = ("filtered", "unfiltered")
K_UNFILTERED = 4
FIELDS = ["set", "filter", "id", "question", "sources", "expected_file",
          "expected_section", "top1_file", "top1_section", "top3", "file_rank", "section_rank",
          "file_hit1", "file_hit3", "section_hit1", "section_hit3", "top1_score"]
EXTRA_FIELDS = ["rewritten_query", "mrr20", "file_rank20", "section_rank20",
                "section_hit3_distinct", "node_recall", "context_chars", "pool_gt4",
                "rewrite_ms", "search_ms", "rerank_ms", "ranked20"]


def pool_by_source(policies_dir: Path) -> dict[str, int]:
    """Chunks per source in the baseline chunking: the size of the pool a filtered search
    draws from. The same for every variant, so the strata are comparable."""
    return pool_sizes([chunk.metadata["source"] for chunk in load_chunks(policies_dir)])


def search(pipeline: RetrievalPipeline, case: Case, source_filter: str) -> SearchTrace:
    sources = case.sources if source_filter == "filtered" else None
    k = default_k(sources) if sources else K_UNFILTERED
    _, trace = pipeline.run(case.question, sources, k, depth=CANDIDATE_DEPTH, keep_ranked=True)
    return trace


def run_case(trace: SearchTrace, case: Case, source_filter: str, pool: int) -> dict:
    node = [(h.file, h.section, h.score) for h in trace.hits]
    ranked = [(h.file, h.section, h.score) for h in trace.ranked]
    sections = case.expected_sections
    file_rank = rank_of_any(node, case.expected_file)
    section_rank = rank_of_any(node, case.expected_file, sections) if sections else None
    unique = distinct_sections(ranked)
    file_rank20 = rank_of_any(ranked, case.expected_file)
    section_rank20 = rank_of_any(ranked, case.expected_file, sections) if sections else None
    section_distinct = rank_of_any(unique, case.expected_file, sections) if sections else None
    timings = trace.timings
    row = {
        "set": case.set, "filter": source_filter, "id": case.id, "question": case.question,
        "sources": "+".join(case.sources) if source_filter == "filtered" else "all",
        "expected_file": case.expected_file, "expected_section": case.expected_section or "",
        "top1_file": node[0][0] if node else "", "top1_section": node[0][1] if node else "",
        "top3": " | ".join(f"{f}::{s}" for f, s, _ in node[:3]),
        "file_rank": file_rank or "", "section_rank": section_rank or "",
        "top1_score": round(node[0][2], 4) if node else "",
        "rewritten_query": trace.rewritten_query or "",
        "mrr20": round(reciprocal_rank(section_rank20 if sections else file_rank20), 4),
        "file_rank20": file_rank20 or "", "section_rank20": section_rank20 or "",
        "node_recall": hit(section_rank if sections else file_rank, len(node) or 1),
        "context_chars": sum(h.chars for h in trace.hits), "pool_gt4": pool > 4,
        "rewrite_ms": round(timings.rewrite_ms, 1) if trace.rewrite else "",
        "search_ms": round(timings.search_ms, 1),
        "rerank_ms": round(timings.rerank_ms, 1) if trace.rerank else "",
        "ranked20": " | ".join(f"{h.chunk_id}:{h.score:.3f}" for h in trace.ranked),
    }
    for k in (1, 3):
        row[f"file_hit{k}"] = hit(file_rank, k)
        row[f"section_hit{k}"] = hit(section_rank, k) if sections else ""
    row["section_hit3_distinct"] = hit(section_distinct, 3) if sections else ""
    return row


TIE = 5e-3  # two identical calls differ by up to about 1.5e-3 in score (embedding endpoint)


def same_result(a: list[Hit], b: list[Hit]) -> bool:
    """The same chunks with scores that agree within TIE. The order may differ: chunks whose
    scores are that close swap places between two identical calls (the embedding call and the
    index are not exactly repeatable), so the order of near-ties says nothing about a stage."""
    scores = {h.chunk_id: h.score for h in a}
    return scores.keys() == {h.chunk_id for h in b} and all(
        abs(scores[h.chunk_id] - h.score) <= TIE for h in b
    )


def control(
    pipeline: RetrievalPipeline, cases: list[Case], plain: RetrievalPipeline | None = None
) -> tuple[int, int]:
    """(wrong, reordered): searches whose depth-20 view, cut to the node's k, has other chunks
    or other scores than a plain search; and searches with the same result in another order
    (near-ties, see `same_result`)."""
    plain = plain or RetrievalPipeline("off", "off")
    wrong = reordered = 0
    for case in cases:
        for source_filter in FILTERS:
            sources = case.sources if source_filter == "filtered" else None
            k = default_k(sources) if sources else K_UNFILTERED
            deep = pipeline.run(case.question, sources, k, CANDIDATE_DEPTH)[1].hits
            base = plain.run(case.question, sources, k)[1].hits
            if not same_result(deep, base):
                wrong += 1
            elif [h.chunk_id for h in deep] != [h.chunk_id for h in base]:
                reordered += 1
    return wrong, reordered


def datasets(
    names: tuple[str, ...], cases: list[Case], frozen: dict[str, str]
) -> list[DatasetInfo]:
    infos = []
    for name in names:
        ref = file_ref(set_path(name))
        count = sum(c.set == name for c in cases)
        infos.append(DatasetInfo(id=name, path=ref.path, sha256=ref.sha256, n=count,
                                 frozen=True if name in frozen else None))
    return infos


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return path


def build_manifest(
    run_id: str, started: datetime, traces: list[SearchTrace], cases: list[Case], args, *,
    names: tuple[str, ...], modes: tuple[str, ...], frozen: dict[str, str], wall: float,
    rows_path: Path, build_seconds: float | None = None,
) -> RunManifest:
    settings = get_settings()
    rewrites = [t.rewrite for t in traces if t.rewrite]
    fresh = [r for r in rewrites if not r.cached]
    costs = [r.cost_usd for r in fresh if r.cost_usd is not None]
    reranks = [t.rerank for t in traces if t.rerank]
    reranker = get_reranker() if settings.rerank == "cross" else None
    stages = {"search": stage_stats([t.timings.search_ms for t in traces])}
    if reranks:
        stages["rerank"] = stage_stats([t.timings.rerank_ms for t in traces if t.rerank])
    if rewrites:
        stages["rewrite"] = stage_stats([t.timings.rewrite_ms for t in traces if t.rewrite])
    return RunManifest(
        run_id=run_id, started_at=started, finished_at=datetime.now(UTC), plan=plan_ref(),
        stage="retrieval", variant=variant_id(settings), note=args.note, code=code_info(),
        datasets=datasets(names, cases, frozen), index=index_info(build_seconds),
        retrieval=retrieval_info(list(modes)),
        reranker=reranker_info(
            reranker.load_seconds if reranker else None,
            sum(r.pairs for r in reranks), sum(r.longer_than_max for r in reranks), reranker,
        ),
        rewriter=rewriter_info(
            args.rewrite_cache, len(fresh), len(rewrites) - len(fresh),
            (sum(r.tokens_in for r in fresh), sum(r.tokens_out for r in fresh)),
            sum(1 for r in rewrites if r.error),
        ),
        env=env_info(), timing=TimingInfo(wall_seconds=round(wall, 2), stages=stages),
        cost=CostInfo(
            total_usd=round(sum(costs), 6), nodes_without_cost=len(fresh) - len(costs),
            peak_rss_mb=peak_rss_mb(),
            note="query embeddings are not included (a few cents at most)",
        ),
        outcome=OutcomeInfo(files=[file_ref(rows_path)]),
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--set", nargs="+", choices=[*DEV_SETS, *HELDOUT_SETS], dest="sets")
    parser.add_argument("--mode", choices=FILTERS, help="one source mode (default: both)")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--limit", type=int, help="first N cases per set (a smoke run)")
    parser.add_argument("--rewrite-cache", type=Path, help="file that keeps the rewrites")
    parser.add_argument("--control", action="store_true", help="check depth-20 vs plain search")
    parser.add_argument("--dry-run", action="store_true", help="count the work, call nothing")
    parser.add_argument("--note", help="free text for the manifest (e.g. 'idle machine')")
    add_variant_arguments(parser)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    settings = get_settings()
    apply_variant(settings, args)
    names = tuple(args.sets or DEV_SETS)
    frozen = require_frozen([n for n in names if n in HELDOUT_SETS])
    modes = (args.mode,) if args.mode else FILTERS
    cases = load_cases(settings.policies_dir, names)
    if args.limit:
        cases = [c for n in names for c in [x for x in cases if x.set == n][: args.limit]]
    searches = len(cases) * len(modes)
    if args.dry_run:
        calls = searches if settings.rewrite == "llm" else 0
        pairs = searches * CANDIDATE_DEPTH * 2 if settings.rerank == "cross" else 0
        print(f"variant {variant_id(settings)}: {len(cases)} cases x {len(modes)} modes = "
              f"{searches} searches; rewrite calls <= {calls}; rerank pairs ~ {pairs}")
        return

    started = datetime.now(UTC)
    result = build_index()
    print(f"index {result.collection}: {'rebuilt' if result.rebuilt else 'up to date'}")
    cache = RewriteCache(args.rewrite_cache) if args.rewrite_cache else None
    pipeline = RetrievalPipeline.from_settings()
    pipeline.rewriter = Rewriter(cache)
    if args.control:
        wrong, reordered = control(pipeline, cases)
        print(f"control: {wrong} of {searches} searches differ from the plain search "
              f"({reordered} more only swap near-tied chunks)")
        raise SystemExit(1 if wrong and settings.rerank == "off" else 0)

    pools, source_of = pool_by_source(settings.policies_dir), source_ids(settings.policies_dir)
    traces, rows = [], []
    begin = time.perf_counter()
    for source_filter in modes:
        for case in cases:
            trace = search(pipeline, case, source_filter)
            traces.append(trace)
            pool = pools.get(source_of[case.expected_file], 0)
            rows.append(run_case(trace, case, source_filter, pool))
    wall = time.perf_counter() - begin
    if cache:
        cache.save()

    run_id = new_run_id(variant_id(settings), "retrieval")
    directory = args.output_dir or RUNS_DIR / run_id
    rows_path = write_csv(directory / "retrieval_rows.csv", [*FIELDS, *EXTRA_FIELDS], rows)
    legacy_run = (is_baseline(settings) and not args.output_dir and not args.mode
                  and not args.limit and set(names) == set(DEV_SETS))
    if legacy_run:
        write_csv(CSV_PATH, FIELDS, rows)  # the tracked file of the earlier runs, same columns
    manifest = build_manifest(run_id, started, traces, cases, args, names=names, modes=modes,
                              frozen=frozen, wall=wall, rows_path=rows_path,
                              build_seconds=build_seconds_of(result))
    write_manifest(directory, manifest)
    dumped = [t.model_dump(mode="json") for t in traces]
    (directory / "traces.json").write_text(json.dumps(dumped, ensure_ascii=False) + "\n")
    print(f"variant {manifest.variant}: {len(cases)} cases x {len(modes)} modes -> {directory}\n")
    print(summary(rows) + "\n\n" + experiment_summary(rows) + "\n\n" + stratum_summary(rows))
    print("\nMisses:\n" + misses(rows))


if __name__ == "__main__":
    main()
