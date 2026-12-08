"""Compare two result files of evals/run_cases.py: accuracy, abstention, false-unclear, changes.

No LLM and no cost: it only reads the two JSON files. Run it from backend/:

    uv run python evals/compare_regression.py evals/results/OLD.json evals/results/NEW.json

The files must have the same model, retrieval mode, number of runs and `confirmed_only`, or the
comparison is not like for like and the script stops. Cases are split by the files themselves:
the cases in both files are compared; cases only in the new file (for example new edge cases) are
listed separately, row by row.

Definitions (per metric, summed over the runs):

- abstention rate: of the checks whose label is `unclear`, the share where the result is `unclear`.
- false-unclear rate: of the checks whose label is not `unclear`, the share where the result is
  `unclear`. A stopped check and a quote verification also end as `unclear`; they are counted.
"""

import argparse
from collections import defaultdict
from dataclasses import dataclass, fields
from pathlib import Path

from pydantic import BaseModel

UNCLEAR = "unclear"
METRICS = (("verdict", "verdict_rows"), ("monetization", "monetization_rows"))


class Row(BaseModel):
    """One scored check of one run (written by `reporting.write_json`)."""

    id: str
    check: str
    expected: str
    actual: str
    match: str


class Run(BaseModel):
    verdict_accuracy_pct: float
    monetization_accuracy_pct: float
    errored_cases: int
    verdict_rows: list[Row]
    monetization_rows: list[Row]
    errors: dict[str, list[str]]


class Result(BaseModel):
    """The part of a results file that this script reads; other fields are ignored."""

    model: str
    retrieval: str
    runs: int
    confirmed_only: bool
    total_seconds: float
    total_cost_usd: float
    nodes_without_cost: int
    per_run: list[Run]


@dataclass
class Counts:
    rows: int = 0
    right: int = 0
    unclear_label: int = 0  # rows whose label is `unclear`
    abstained: int = 0  # ... and whose result is `unclear`
    other_label: int = 0  # rows whose label is not `unclear`
    false_unclear: int = 0  # ... and whose result is `unclear`

    def add(self, row: Row) -> None:
        self.rows += 1
        self.right += row.match == "yes"
        if label_of(row.expected) == UNCLEAR:
            self.unclear_label += 1
            self.abstained += row.actual == UNCLEAR
        else:
            self.other_label += 1
            self.false_unclear += row.actual == UNCLEAR


def label_of(expected: str) -> str:
    """The label without its status: `unclear (confirmed)` -> `unclear`."""
    return expected.split(" (")[0]


def pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}" if whole else "n/a"


def load(path: Path) -> Result:
    return Result.model_validate_json(path.read_text(encoding="utf-8"))


def case_ids(result: Result) -> set[str]:
    return {row.id for run in result.per_run for row in run.verdict_rows}


def ensure_comparable(old: Result, new: Result) -> None:
    for name in ("model", "retrieval", "runs", "confirmed_only"):
        if getattr(old, name) != getattr(new, name):
            raise SystemExit(
                f"Not like for like: {name} is {getattr(old, name)!r} in the old file and "
                f"{getattr(new, name)!r} in the new one."
            )


def tally(result: Result, attr: str, ids: set[str]) -> list[Counts]:
    """One Counts per run, over the rows of the given cases."""
    per_run = []
    for run in result.per_run:
        counts = Counts()
        for row in getattr(run, attr):
            if row.id in ids:
                counts.add(row)
        per_run.append(counts)
    return per_run


def summed(per_run: list[Counts]) -> Counts:
    return Counts(**{f.name: sum(getattr(c, f.name) for c in per_run) for f in fields(Counts)})


def print_scores(group: str, tag: str, result: Result, ids: set[str]) -> None:
    for metric, attr in METRICS:
        per_run = tally(result, attr, ids)
        t = summed(per_run)
        runs = " / ".join(pct(c.right, c.rows) for c in per_run)
        print(
            f"{group:11} {tag:3} {metric:12} accuracy {t.right}/{t.rows} ({pct(t.right, t.rows)} %)"
            f" runs {runs} | abstention {t.abstained}/{t.unclear_label}"
            f" | false-unclear {t.false_unclear}/{t.other_label}"
            f" ({pct(t.false_unclear, t.other_label)} %)"
        )


def matched_runs(result: Result, attr: str, ids: set[str]) -> dict[tuple[str, str], int]:
    """(case, check) -> number of runs in which the result matched the label."""
    out: dict[tuple[str, str], int] = defaultdict(int)
    for run in result.per_run:
        for row in getattr(run, attr):
            if row.id in ids:
                out[(row.id, row.check)] += row.match == "yes"
    return out


def print_changes(old: Result, new: Result, ids: set[str]) -> None:
    for metric, attr in METRICS:
        before, after = matched_runs(old, attr, ids), matched_runs(new, attr, ids)
        runs = new.runs

        def unstable(counts: dict[tuple[str, str], int], runs: int = runs) -> int:
            return sum(1 for n in counts.values() if 0 < n < runs)

        print(f"{metric}: unstable checks {unstable(before)} -> {unstable(after)}")
        for key in sorted(set(before) | set(after)):
            if before.get(key) != after.get(key):
                print(f"  changed {key[0]} / {key[1]}: {before.get(key)}/{runs} -> "
                      f"{after.get(key)}/{runs}")


def print_new_cases(new: Result, ids: set[str]) -> None:
    """Every check of the cases that are only in the new file: label, results, matched runs."""
    for metric, attr in METRICS:
        results: dict[tuple[str, str], list[Row]] = defaultdict(list)
        for run in new.per_run:
            for row in getattr(run, attr):
                if row.id in ids:
                    results[(row.id, row.check)].append(row)
        for (case, check), rows in sorted(results.items()):
            right = sum(row.match == "yes" for row in rows)
            print(f"{metric} {case} / {check}: expected {rows[0].expected}, actual "
                  f"{[row.actual for row in rows]}, matched {right}/{len(rows)}")


def print_totals(name: str, result: Result) -> None:
    stopped = [(case, msg) for run in result.per_run for case, msgs in run.errors.items()
               for msg in msgs]
    errored = sum(run.errored_cases for run in result.per_run)
    print(f"{name}: {result.model}, {result.retrieval}, {result.runs} runs | cost "
          f"${result.total_cost_usd:.4f} ({result.nodes_without_cost} node(s) without cost), "
          f"{result.total_seconds} s | stopped checks {len(stopped)}, errored cases {errored}")
    for case, msg in stopped:
        print(f"  stopped: {case}: {msg}")


def main(args: argparse.Namespace) -> None:
    old, new = load(args.old), load(args.new)
    ensure_comparable(old, new)
    shared = case_ids(old) & case_ids(new)
    only_new = case_ids(new) - case_ids(old)
    print_totals("old", old)
    print_totals("new", new)
    print(f"\ncases in both files: {len(shared)}; only in the new file: {len(only_new)}")
    print_scores("shared", "old", old, shared)
    print_scores("shared", "new", new, shared)
    if only_new:
        print_scores("new only", "new", new, only_new)
    print_scores("all (new)", "new", new, case_ids(new))
    print("\nChanges on the shared cases (runs that matched the label):")
    print_changes(old, new, shared)
    if only_new:
        print("\nCases only in the new file:")
        print_new_cases(new, only_new)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("old", type=Path, help="results file of the earlier run")
    parser.add_argument("new", type=Path, help="results file of the new run")
    main(parser.parse_args())
