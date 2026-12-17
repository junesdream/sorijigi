"""RAGAS on a sample of findings: context precision, context recall, faithfulness (plan section 6).

An optional, secondary measure, run on a sample (--limit, default 30). The judge is Claude Haiku
(RAGAS_JUDGE_MODEL, default claude-haiku-5-5) on the Anthropic API directly (ANTHROPIC_API_KEY in
backend/.env), the same for every variant; it is not a flag, and the manifest records it. It
needs an end-to-end result file AND its search log of the same run:
  uv run python evals/run_cases.py --output r.json --search-log r_searches.json
  uv sync --extra ragas
  uv run python evals/ragas_eval.py r.json r_searches.json [--limit 30] [--dry-run]
      [--price-in USD --price-out USD]   (per million tokens, for the cost line; see below)
A sample per finding: user_input = the check message the agent got; retrieved_contexts = the
chunks the agent's searches returned for that check (from the log); response = the finding as
text; reference = the label (verdict, monetization, key action). --dry-run builds the samples
and prints their number and the planned judge calls; it needs no ragas and calls no model.
No number here is a decision rule, only a cross-check of the primary metrics. Anthropic reports
tokens, not a cost, and the project never estimates one: the judge's calls and tokens are counted
apart from OpenRouter's cost, and a dollar figure exists only when you pass the prices of the
model per million tokens (it is then marked as computed from them in the manifest).
Writes ragas_scores.json and manifest.json to --output-dir (default evals/results/runs/<id>).
"""

import argparse
import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from exclusions import NONE, Exclusion, add_exclusion_argument, load_exclusions
from manifest import (
    code_info,
    env_info,
    file_ref,
    index_info,
    new_run_id,
    peak_rss_mb,
    plan_ref,
    write_manifest,
)
from safety_metrics import load_labels

from music_rights_agent.config import get_settings
from music_rights_agent.graph.prompts import build_check_message
from music_rights_agent.schemas.eval import EvalCase, EvalOutput, FindingRecord
from music_rights_agent.schemas.experiment import (
    CostInfo,
    DatasetInfo,
    JudgeInfo,
    OutcomeInfo,
    RunManifest,
    SearchLog,
    TimingInfo,
)
from music_rights_agent.schemas.report import Finding

RUNS_DIR = Path(__file__).parent / "results" / "runs"
METRICS = ("context_precision", "context_recall", "faithfulness")
FINISHED_REASONS = ("end_turn", "stop_sequence")  # Anthropic stop_reason: complete
CALLS_PER_SAMPLE = 3  # a rough planning figure: each metric makes one or more judge calls


def render_finding(finding: Finding) -> str:
    """The finding as the answer RAGAS judges: every claim the model wrote, with its quotes."""
    lines = [f"Verdict: {finding.verdict.value}. Monetization: {finding.monetization}.",
             finding.reasoning, f"Monetization: {finding.monetization_note}"]
    lines += [f"Required action: {a}" for a in finding.required_actions]
    lines += [f"Monetization condition: {c}" for c in finding.monetization_conditions]
    lines += [f'Quote from {c.file}: "{c.quote}"' for c in finding.citations]
    return "\n".join(lines)


def reference_for(
    case: EvalCase, record: FindingRecord, exclusions: frozenset[Exclusion] = NONE
) -> str | None:
    """The labelled answer the judge compares with. An excluded (ambiguous) monetization label
    is left out of the text; an excluded verdict label leaves no reference at all."""
    expected = case.expected.get(record.check)
    row = (record.case_id, str(record.check))
    if expected is None or (*row, "verdict") in exclusions:
        return None
    text = f"Verdict: {expected.verdict.value}."
    if expected.expected_monetization and (*row, "monetization") not in exclusions:
        text += f" Monetization: {expected.expected_monetization}."
    return f"{text} Key action: {expected.key_action}"


def build_samples(
    output: EvalOutput, labels: dict[str, EvalCase], log: SearchLog,
    chunk_texts: Callable[[list[str]], dict[str, str]], limit: int | None = None,
    exclusions: frozenset[Exclusion] = NONE,
) -> tuple[list[dict], dict[str, int]]:
    """RAGAS rows for the findings that have a label and retrieved chunks, in a fixed order, and
    what was left out and why."""
    skipped = {"stopped_or_error": 0, "no_label": 0, "no_chunks": 0}
    by_check: dict[tuple[str, int, str], list[str]] = {}
    for entry in log.searches:
        ids = by_check.setdefault((entry.case_id, entry.run, entry.check), [])
        ids += [h.chunk_id for h in entry.trace.hits if h.chunk_id not in ids]
    samples: list[dict] = []
    for record in sorted(output.findings, key=lambda r: (r.run, r.case_id, str(r.check))):
        if record.error:
            skipped["stopped_or_error"] += 1
            continue
        case = labels.get(record.case_id)
        reference = reference_for(case, record, exclusions) if case else None
        if reference is None:
            skipped["no_label"] += 1
            continue
        ids = by_check.get((record.case_id, record.run, str(record.check)), [])
        texts = chunk_texts(ids) if ids else {}  # Chroma refuses an empty id list
        contexts = [texts[i] for i in ids if i in texts]
        if not contexts:
            skipped["no_chunks"] += 1
            continue
        samples.append({
            "user_input": build_check_message(record.check, output.cases[record.case_id]),
            "retrieved_contexts": contexts, "response": render_finding(record.finding),
            "reference": reference, "case_id": record.case_id, "run": record.run,
            "check": str(record.check),
        })
        if limit and len(samples) >= limit:
            break
    return samples, skipped


def averages(rows: list[dict]) -> dict[str, float | None]:
    """Mean of every metric over the rows that have a number for it (NaN = not computed)."""
    result: dict[str, float | None] = {}
    for name in METRICS:
        values = [r[name] for r in rows
                  if isinstance(r.get(name), int | float) and r[name] == r[name]]
        result[name] = round(sum(values) / len(values), 4) if values else None
    return result


def missing_scores(rows: list[dict]) -> int:
    """Sample x metric cells without a number: a judge call that failed leaves None or NaN."""
    return sum(1 for r in rows for name in METRICS
               if not isinstance(r.get(name), int | float) or r[name] != r[name])


def judge_info(
    samples: int, calls: int | None, tokens: tuple[int, int] | None,
    prices: tuple[float, float] | None = None, ragas_version: str | None = None,
    scores_missing: int | None = None,
) -> JudgeInfo:
    """The judge record of the manifest. `calls` None = the recorder saw no call (not measured)."""
    info = JudgeInfo(
        model=get_settings().ragas_judge_model, ragas_version=ragas_version,
        metrics=list(METRICS), samples=samples, calls=calls, scores_missing=scores_missing,
        tokens_in=tokens[0] if tokens else None, tokens_out=tokens[1] if tokens else None,
        cost_note="Anthropic reports tokens, not a cost: no price is built in or estimated",
    )
    if prices and tokens:
        info.price_per_mtok_in, info.price_per_mtok_out = prices
        info.cost_usd = round(tokens[0] * prices[0] / 1e6 + tokens[1] * prices[1] / 1e6, 6)
        info.cost_note = "computed from the prices given on the command line, not reported"
    return info


def anthropic_finished(response) -> bool:
    """Did every generation end by itself? RAGAS reads `finish_reason` first, and langchain-
    anthropic puts `end_turn` there, which RAGAS only accepts as a `stop_reason`: every complete
    answer looked cut off. Anthropic's own `stop_reason` decides here; `max_tokens` is a cut."""
    reasons = [getattr(g[0], "message", None) for g in response.generations]
    return all(m is not None and m.response_metadata.get("stop_reason") in FINISHED_REASONS
               for m in reasons)


def ragas_judge():
    """The judge for RAGAS: the Anthropic client of llm.py in RAGAS's adapter. RAGAS sets a
    temperature of its own before every call, which the model rejects (HTTP 400); the adapter's
    bypass_temperature switches that off, and `anthropic_finished` replaces its finish check."""
    from ragas.llms import LangchainLLMWrapper

    from music_rights_agent.llm import get_ragas_judge_llm

    return LangchainLLMWrapper(
        get_ragas_judge_llm(), bypass_temperature=True, is_finished_parser=anthropic_finished
    )


def score(samples: list[dict]) -> tuple[list[dict], int, tuple[int, int], str | None]:
    """Run RAGAS (legacy metric classes, pinned ragas<1.0) with the Anthropic judge. Returns the
    rows, the calls the recorder saw, its (tokens in, tokens out) and the ragas version."""
    try:
        from importlib.metadata import version

        from ragas import EvaluationDataset, evaluate
        from ragas.metrics import Faithfulness, LLMContextPrecisionWithReference, LLMContextRecall
    except ImportError as exc:
        raise SystemExit("RAGAS needs the optional extra: uv sync --extra ragas") from exc
    from music_rights_agent.graph.usage import record_usage

    keys = ("user_input", "retrieved_contexts", "response", "reference")
    dataset = EvaluationDataset.from_list([{k: s[k] for k in keys} for s in samples])
    with record_usage() as usage:
        result = evaluate(
            dataset, llm=ragas_judge(), raise_exceptions=False, show_progress=False,
            metrics=[LLMContextPrecisionWithReference(), LLMContextRecall(), Faithfulness()],
        )
    rows = []
    for sample, scores in zip(samples, result.scores, strict=True):
        rows.append({"case_id": sample["case_id"], "run": sample["run"], "check": sample["check"],
                     "context_precision": scores.get("llm_context_precision_with_reference"),
                     "context_recall": scores.get("context_recall"),
                     "faithfulness": scores.get("faithfulness")})
    return rows, usage.calls_started, (usage.tokens_in, usage.tokens_out), version("ragas")


def write_run(
    directory: Path, log: SearchLog, inputs: list[tuple[Path, int]], judge: JudgeInfo,
    note: str | None, payload: dict, started: datetime, wall: float,
) -> Path:
    """ragas_scores.json and the manifest (stage `ragas`). OpenRouter was not used: its cost is
    0.0 here, and everything the judge used is in `judge`. `inputs`: (file, items in it)."""
    directory.mkdir(parents=True, exist_ok=True)
    scores = directory / "ragas_scores.json"
    scores.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    datasets = []
    for path, count in inputs:
        ref = file_ref(path)
        datasets.append(DatasetInfo(id=f"input:{path.name}", path=ref.path, sha256=ref.sha256,
                                    n=count))
    manifest = RunManifest(
        run_id=new_run_id(log.variant, "ragas"), started_at=started,
        finished_at=datetime.now(UTC), plan=plan_ref(), stage="ragas", variant=log.variant,
        note=note, code=code_info(), index=index_info(), judge=judge, env=env_info(),
        datasets=datasets, timing=TimingInfo(wall_seconds=round(wall, 1)),
        cost=CostInfo(total_usd=0.0, peak_rss_mb=peak_rss_mb(),
                      note="OpenRouter: no calls in this run; the Anthropic judge is in `judge`"),
        outcome=OutcomeInfo(files=[file_ref(scores)]),
    )
    return write_manifest(directory, manifest)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("result", type=Path, help="run_cases.py --output file")
    parser.add_argument("search_log", type=Path, help="run_cases.py --search-log file")
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--cases-dir", type=Path, help="labelled cases of that run")
    parser.add_argument("--output-dir", type=Path, help="default: evals/results/runs/<run id>")
    parser.add_argument("--price-in", type=float, help="judge USD per million input tokens")
    parser.add_argument("--price-out", type=float, help="judge USD per million output tokens")
    parser.add_argument("--note", help="free text for the manifest")
    add_exclusion_argument(parser)
    parser.add_argument("--dry-run", action="store_true", help="build the samples, call nothing")
    args = parser.parse_args()
    if (args.price_in is None) != (args.price_out is None):
        parser.error("--price-in and --price-out go together")
    settings = get_settings()
    output = EvalOutput.model_validate_json(args.result.read_text("utf-8"))
    log = SearchLog.model_validate_json(args.search_log.read_text("utf-8"))
    settings.chunking = log.chunking  # the chunk ids of the log belong to that collection
    from music_rights_agent.rag.store import get_chunk_texts

    labels = load_labels(args.cases_dir) if args.cases_dir else load_labels()
    samples, skipped = build_samples(output, labels, log, get_chunk_texts, args.limit,
                                     load_exclusions(args.exclusions))
    print(f"{len(samples)} samples (left out: {skipped}); judge {settings.ragas_judge_model} "
          "(Anthropic API)")
    if args.dry_run or not samples:
        print(f"dry run: about {len(samples) * CALLS_PER_SAMPLE} judge calls, none made")
        return
    try:
        settings.require_anthropic_key()
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    started, begin = datetime.now(UTC), time.perf_counter()
    rows, calls, tokens, ragas_version = score(samples)
    prices = (args.price_in, args.price_out) if args.price_in is not None else None
    missing = missing_scores(rows)
    judge = judge_info(len(rows), calls or None, tokens if calls else None, prices, ragas_version,
                       missing)
    means = averages(rows)
    print(means)
    seen = f"{judge.calls} calls started, {judge.tokens_in} tokens in, {judge.tokens_out} out"
    print(f"judge (Anthropic, separate from OpenRouter): {seen if judge.calls else 'not measured'};"
          f" cost: {'n/a' if judge.cost_usd is None else f'${judge.cost_usd:.4f}'}")
    if missing:
        print(f"WARNING: {missing} of {len(rows) * len(METRICS)} scores are missing: judge calls "
              "failed (the errors are printed above)")
    payload = {"judge": judge.model_dump(), "n": len(rows), "skipped": skipped, "means": means,
               "rows": rows}
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    directory = args.output_dir or RUNS_DIR / f"{run_id}-{log.variant}-ragas"
    inputs = [(args.result, len(output.findings)), (args.search_log, len(log.searches))]
    path = write_run(directory, log, inputs, judge, args.note, payload, started,
                     time.perf_counter() - begin)
    print(f"manifest written to {path}")
    if missing == len(rows) * len(METRICS):
        raise SystemExit("every judge call failed: no score was computed")


if __name__ == "__main__":
    main()
