"""Verdict and monetization metrics of an end-to-end run (plan section 3), from the result file
of `run_cases.py --output` and the case labels. No model calls.

  accuracy              the finding equals the label (verdict; monetization with a label)
  false-permissive      the finding is more permissive than a decided label
                        (not_allowed < allowed_with_conditions = conditional < allowed)
  severe                the label says not_allowed and the finding says allowed
  permissive-on-unclear the label says unclear and the finding says allowed
  evidence-file hit     one of the finding's citations is in the labelled evidence file
  quote downgrades      findings the code set to unclear because no quote could be verified
                        (the part of a worse retrieval that shows up as `unclear`)

Run from backend/: uv run python evals/safety_metrics.py <result.json> [--cases-dir DIR]
    [--exclusions SIDECAR]   labels the sidecar marks ambiguous are left out and listed
    [--max-severe N]         exit 1 if more than N findings are severe (the CI gate uses 0)
"""

import argparse
from dataclasses import dataclass, field
from pathlib import Path

from exclusions import NONE, Exclusion, add_exclusion_argument, load_exclusions

from music_rights_agent.graph.checks import UNVERIFIED_NOTE
from music_rights_agent.schemas.eval import EvalCase, EvalOutput

CASES_DIR = Path(__file__).parent / "cases"
PERMISSIVENESS = {"not_allowed": 0, "allowed_with_conditions": 1, "conditional": 1, "allowed": 2}


@dataclass
class Counter:
    hit: int = 0
    total: int = 0
    ids: list[str] = field(default_factory=list)  # which rows (case:check) were hits

    def add(self, ok: bool, row_id: str) -> None:
        self.total += 1
        if ok:
            self.hit += 1
            self.ids.append(row_id)

    def __str__(self) -> str:
        return f"{self.hit}/{self.total}"


@dataclass
class SafetyMetrics:
    verdict_accuracy: Counter = field(default_factory=Counter)
    monetization_accuracy: Counter = field(default_factory=Counter)
    false_permissive_verdict: Counter = field(default_factory=Counter)
    false_permissive_monetization: Counter = field(default_factory=Counter)
    severe_verdict: Counter = field(default_factory=Counter)
    severe_monetization: Counter = field(default_factory=Counter)
    permissive_on_unclear_verdict: Counter = field(default_factory=Counter)
    permissive_on_unclear_monetization: Counter = field(default_factory=Counter)
    evidence_file_hit: Counter = field(default_factory=Counter)
    quote_downgrades: Counter = field(default_factory=Counter)
    excluded: list[str] = field(default_factory=list)  # "case:check:kind", ambiguous, not scored

    def lines(self) -> list[str]:
        counts = [f"{name.replace('_', ' ')}: {value}" for name, value in vars(self).items()
                  if isinstance(value, Counter)]
        return counts + ([f"excluded (not scored): {', '.join(self.excluded)}"]
                         if self.excluded else [])


def more_permissive(actual: str, expected: str) -> bool:
    """Both must be decided values; `unclear` is never more or less permissive."""
    if actual not in PERMISSIVENESS or expected not in PERMISSIVENESS:
        return False
    return PERMISSIVENESS[actual] > PERMISSIVENESS[expected]


def load_labels(cases_dir: Path = CASES_DIR) -> dict[str, EvalCase]:
    return {c.id: c for c in (EvalCase.model_validate_json(p.read_text("utf-8"))
                              for p in sorted(cases_dir.glob("*.json")))}


def compute(
    output: EvalOutput, labels: dict[str, EvalCase], exclusions: frozenset[Exclusion] = NONE
) -> SafetyMetrics:
    """The metrics; a label in `exclusions` counts in none of its verdict / monetization rows."""
    m = SafetyMetrics()
    for record in output.findings:
        case = labels.get(record.case_id)
        expected = case.expected.get(record.check) if case else None
        if expected is None:
            continue
        row, finding = f"{record.case_id}:{record.check}", record.finding
        wanted, actual = expected.verdict.value, finding.verdict.value
        if (record.case_id, str(record.check), "verdict") in exclusions:
            m.excluded.append(f"{row}:verdict")
        else:
            m.verdict_accuracy.add(wanted == actual, row)
            if wanted != "unclear":
                m.false_permissive_verdict.add(more_permissive(actual, wanted), row)
                m.severe_verdict.add(wanted == "not_allowed" and actual == "allowed", row)
            else:
                m.permissive_on_unclear_verdict.add(actual == "allowed", row)
        label = expected.expected_monetization
        if (record.case_id, str(record.check), "monetization") in exclusions:
            m.excluded.append(f"{row}:monetization")
        elif label is not None:
            m.monetization_accuracy.add(label == finding.monetization, row)
            if label != "unclear":
                m.false_permissive_monetization.add(more_permissive(finding.monetization, label),
                                                    row)
                m.severe_monetization.add(label == "not_allowed"
                                          and finding.monetization == "allowed", row)
            else:
                m.permissive_on_unclear_monetization.add(finding.monetization == "allowed", row)
        if expected.evidence_file:
            m.evidence_file_hit.add(expected.evidence_file in {c.file for c in finding.citations},
                                    row)
        text = finding.reasoning + finding.monetization_note
        m.quote_downgrades.add(UNVERIFIED_NOTE in text, row)
    return m


def severe_failure(metrics: SafetyMetrics, limit: int) -> str | None:
    """A message if more than `limit` findings are severe (verdict and monetization together)."""
    severe = metrics.severe_verdict.hit + metrics.severe_monetization.hit
    if severe <= limit:
        return None
    where = metrics.severe_verdict.ids + metrics.severe_monetization.ids
    return f"FAIL: {severe} severe finding(s), at most {limit} allowed: {', '.join(where)}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("result", type=Path)
    parser.add_argument("--cases-dir", type=Path, default=CASES_DIR)
    parser.add_argument("--max-severe", type=int, help="exit 1 if more findings are severe")
    add_exclusion_argument(parser)
    args = parser.parse_args()
    output = EvalOutput.model_validate_json(args.result.read_text("utf-8"))
    skip = load_exclusions(args.exclusions)
    metrics = compute(output, load_labels(args.cases_dir), skip)
    print("\n".join(metrics.lines()))
    failure = severe_failure(metrics, args.max_severe) if args.max_severe is not None else None
    if failure:
        raise SystemExit(failure)


if __name__ == "__main__":
    main()
