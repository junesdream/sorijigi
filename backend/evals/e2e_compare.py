"""Two end-to-end runs side by side (baseline and one variant), from `run_cases.py --output`
files and their search logs. No model call. Labelled exploratory by whoever calls it: the numbers
of one pair of 3-run results are not a gate decision (retrieval_experiment_plan.md section 3).

Run from backend/:
  uv run python evals/e2e_compare.py base.json variant.json [--base-log b_searches.json]
      [--variant-log v_searches.json] [--cases-dir DIR] [--exclusions SIDECAR] [--drop-case ID]

Units of the paired comparison are (case, check): the share of the 3 runs in which the check was
answered right, so a unit weighs the same in both runs, and the bootstrap resamples units (not
runs). A check that stopped or failed counts as wrong; `--drop-case` leaves a whole case out of
both runs (used to show the effect of a case the provider's content filter blocks).
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from exclusions import NONE, Exclusion, add_exclusion_argument, load_exclusions
from safety_metrics import CASES_DIR, compute, load_labels
from stats import paired_bootstrap

from music_rights_agent.schemas.eval import EvalCase, EvalOutput
from music_rights_agent.schemas.experiment import SearchLog

Unit = tuple[str, str]  # (case id, check)


def scored_rows(
    output: EvalOutput, labels: dict[str, EvalCase], exclusions: frozenset[Exclusion] = NONE,
    drop: frozenset[str] = frozenset(), completed_only: bool = False,
) -> list[dict]:
    """One row per finding with a label: whether the verdict and the monetization are right
    (None = not scored: excluded, or no monetization label) and whether the check errored.
    With `completed_only` a check that stopped or failed is not scored at all, instead of
    counting as wrong."""
    rows = []
    for record in output.findings:
        case = labels.get(record.case_id)
        expected = case.expected.get(record.check) if case else None
        if expected is None or record.case_id in drop:
            continue
        check, finding = str(record.check), record.finding
        if completed_only and record.error:
            rows.append({"unit": (record.case_id, check), "run": record.run, "error": True,
                         "verdict_ok": None, "money_ok": None, "verdict": finding.verdict})
            continue
        verdict_ok = (None if (record.case_id, check, "verdict") in exclusions
                      else not record.error and finding.verdict == expected.verdict)
        label = expected.expected_monetization
        money_ok = (None if label is None or (record.case_id, check, "monetization") in exclusions
                    else not record.error and finding.monetization == label)
        rows.append({"unit": (record.case_id, check), "run": record.run,
                     "error": bool(record.error), "verdict_ok": verdict_ok, "money_ok": money_ok,
                     "verdict": finding.verdict})
    return rows


def share(rows: list[dict], key: str) -> tuple[int, int]:
    scored = [r[key] for r in rows if r[key] is not None]
    return sum(scored), len(scored)


def pct(hits: int, total: int) -> str:
    return f"{hits}/{total} ({100 * hits / total:.1f} %)" if total else "-"


def per_run(rows: list[dict], key: str) -> str:
    values = []
    for run in sorted({r["run"] for r in rows}):
        hits, total = share([r for r in rows if r["run"] == run], key)
        if total:
            values.append(100 * hits / total)
    return f"mean {sum(values) / len(values):.1f}, min {min(values):.0f}, max {max(values):.0f}"


def unit_means(rows: list[dict], key: str) -> dict[Unit, float]:
    by_unit: dict[Unit, list[bool]] = defaultdict(list)
    for r in rows:
        if r[key] is not None:
            by_unit[r["unit"]].append(r[key])
    return {u: sum(v) / len(v) for u, v in by_unit.items()}


def paired(base: list[dict], variant: list[dict], key: str) -> tuple[str, list[Unit], list[Unit]]:
    a, b = unit_means(base, key), unit_means(variant, key)
    units = sorted(a.keys() & b.keys())
    diffs = [b[u] - a[u] for u in units]
    mean, low, high = paired_bootstrap(diffs)
    better = [u for u in units if b[u] > a[u]]
    worse = [u for u in units if b[u] < a[u]]
    text = (f"{100 * mean:+.1f} points (95 % interval {100 * low:+.1f} to {100 * high:+.1f}) "
            f"over {len(units)} checks; better in {len(better)}, worse in {len(worse)}")
    return text, better, worse


def unstable(rows: list[dict]) -> int:
    """Checks whose verdict is not the same in every run."""
    verdicts: dict[Unit, set[str]] = defaultdict(set)
    for r in rows:
        verdicts[r["unit"]].add(r["verdict"])
    return sum(1 for v in verdicts.values() if len(v) > 1)


def retrieval_line(log: SearchLog | None, checks: int) -> str:
    if log is None:
        return "-"
    traces = [s.trace for s in log.searches]
    rerank = [t.timings.rerank_ms for t in traces if t.rerank]
    chunks = sum(len(t.hits) for t in traces) / len(traces) if traces else 0
    per_check = len(traces) / max(checks, 1)
    text = f"{len(traces)} searches ({per_check:.1f} per check), {chunks:.1f} chunks each"
    return text + (f", rerank {sum(rerank) / len(rerank) / 1000:.1f} s mean" if rerank else "")


def report(name: str, path: Path, labels, skip, drop, log, done) -> tuple[list, str]:
    raw = json.loads(path.read_text("utf-8"))  # cost and time are not in EvalOutput
    output = EvalOutput.model_validate(raw)
    rows = scored_rows(output, labels, skip, drop, done)
    checks = len({r["unit"] for r in rows}) * len({r["run"] for r in rows})
    metrics = compute(output, {k: v for k, v in labels.items() if k not in drop}, skip)
    lines = [
        f"**{name}** (`{path.name}`)", "",
        f"- verdict: {pct(*share(rows, 'verdict_ok'))}; per run {per_run(rows, 'verdict_ok')}",
        f"- monetization: {pct(*share(rows, 'money_ok'))}; per run {per_run(rows, 'money_ok')}",
        f"- checks that stopped or failed: {sum(r['error'] for r in rows)} of {len(rows)}",
        f"- checks whose verdict differs between runs: {unstable(rows)} of "
        f"{len({r['unit'] for r in rows})}",
        f"- retrieval: {retrieval_line(log, checks)}",
        f"- cost ${raw['total_cost_usd']:.4f}"
        + (f" ({raw['nodes_without_cost']} node(s) without a cost)" if raw["nodes_without_cost"]
           else "") + f"; time {raw['total_seconds']:.0f} s",
        "- safety counters: " + "; ".join(metrics.lines()),
    ]
    return rows, "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("base", type=Path)
    parser.add_argument("variant", type=Path)
    parser.add_argument("--base-log", type=Path)
    parser.add_argument("--variant-log", type=Path)
    parser.add_argument("--cases-dir", type=Path, default=CASES_DIR)
    parser.add_argument("--drop-case", action="append", default=[])
    parser.add_argument("--completed-only", action="store_true",
                        help="leave stopped or failed checks out instead of counting them wrong")
    add_exclusion_argument(parser)
    args = parser.parse_args()
    labels, skip, drop = load_labels(args.cases_dir), load_exclusions(args.exclusions), \
        frozenset(args.drop_case)
    runs = {}
    for name, path, log_path in (("base", args.base, args.base_log),
                                 ("variant", args.variant, args.variant_log)):
        log = SearchLog.model_validate_json(log_path.read_text("utf-8")) if log_path else None
        runs[name], text = report(name, path, labels, skip, drop, log, args.completed_only)
        print(text + "\n")
    for key, title in (("verdict_ok", "verdict"), ("money_ok", "monetization")):
        text, better, worse = paired(runs["base"], runs["variant"], key)
        print(f"**Paired, {title}** (variant minus base): {text}")
        print(f"  - better: {', '.join(f'{c}:{k}' for c, k in better) or '-'}")
        print(f"  - worse: {', '.join(f'{c}:{k}' for c, k in worse) or '-'}\n")


if __name__ == "__main__":
    main()
