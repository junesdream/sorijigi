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
"""

import argparse
from dataclasses import dataclass, field
from pathlib import Path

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

    def lines(self) -> list[str]:
        return [f"{name.replace('_', ' ')}: {value}" for name, value in vars(self).items()]


def more_permissive(actual: str, expected: str) -> bool:
    """Both must be decided values; `unclear` is never more or less permissive."""
    if actual not in PERMISSIVENESS or expected not in PERMISSIVENESS:
        return False
    return PERMISSIVENESS[actual] > PERMISSIVENESS[expected]


def load_labels(cases_dir: Path = CASES_DIR) -> dict[str, EvalCase]:
    return {c.id: c for c in (EvalCase.model_validate_json(p.read_text("utf-8"))
                              for p in sorted(cases_dir.glob("*.json")))}


def compute(output: EvalOutput, labels: dict[str, EvalCase]) -> SafetyMetrics:
    m = SafetyMetrics()
    for record in output.findings:
        case = labels.get(record.case_id)
        expected = case.expected.get(record.check) if case else None
        if expected is None:
            continue
        row, finding = f"{record.case_id}:{record.check}", record.finding
        wanted, actual = expected.verdict.value, finding.verdict.value
        m.verdict_accuracy.add(wanted == actual, row)
        if wanted != "unclear":
            m.false_permissive_verdict.add(more_permissive(actual, wanted), row)
            m.severe_verdict.add(wanted == "not_allowed" and actual == "allowed", row)
        else:
            m.permissive_on_unclear_verdict.add(actual == "allowed", row)
        label = expected.expected_monetization
        if label is not None:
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("result", type=Path)
    parser.add_argument("--cases-dir", type=Path, default=CASES_DIR)
    args = parser.parse_args()
    output = EvalOutput.model_validate_json(args.result.read_text("utf-8"))
    print("\n".join(compute(output, load_labels(args.cases_dir)).lines()))


if __name__ == "__main__":
    main()
