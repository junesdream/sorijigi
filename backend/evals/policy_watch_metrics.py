"""Pure scoring of the policy watcher eval: accuracy, precision and recall of "relevant", the
baseline that calls every change relevant, topic agreement and stability over repeated runs."""

from collections import defaultdict
from dataclasses import dataclass

from policy_watch_schema import AssessmentResult


@dataclass(frozen=True)
class Scores:
    n: int
    tp: int
    fp: int
    fn: int
    tn: int

    @property
    def accuracy(self) -> float | None:
        return (self.tp + self.tn) / self.n if self.n else None

    @property
    def precision(self) -> float | None:  # None: nothing was called relevant
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else None

    @property
    def recall(self) -> float | None:  # None: no relevant case among the answered ones
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else None

    @property
    def f1(self) -> float | None:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p and r else None


def score(pairs: list[tuple[bool, bool]]) -> Scores:
    """Scores of (label, prediction) pairs; "positive" = relevant."""
    tp = sum(1 for label, pred in pairs if label and pred)
    fp = sum(1 for label, pred in pairs if not label and pred)
    fn = sum(1 for label, pred in pairs if label and not pred)
    return Scores(n=len(pairs), tp=tp, fp=fp, fn=fn, tn=len(pairs) - tp - fp - fn)


def answered(results: list[AssessmentResult]) -> list[AssessmentResult]:
    return [r for r in results if r.error is None and r.predicted_relevant is not None]


def model_scores(results: list[AssessmentResult]) -> Scores:
    return score([(r.label_relevant, bool(r.predicted_relevant)) for r in answered(results)])


def baseline_scores(results: list[AssessmentResult]) -> Scores:
    """The baseline "every change is relevant", on the same answered case runs as the model."""
    return score([(r.label_relevant, True) for r in answered(results)])


def topic_agreement(results: list[AssessmentResult]) -> tuple[int, int]:
    """(runs whose topics equal the label, relevant runs that the model also called relevant)."""
    both = [r for r in answered(results) if r.label_relevant and r.predicted_relevant]
    return sum(1 for r in both if set(r.predicted_topics) == set(r.label_topics)), len(both)


def unstable_cases(results: list[AssessmentResult]) -> list[str]:
    """Cases whose answer ("relevant" or not) differs between runs."""
    seen: dict[str, set[bool]] = defaultdict(set)
    for r in answered(results):
        seen[r.case_id].add(bool(r.predicted_relevant))
    return sorted(case_id for case_id, values in seen.items() if len(values) > 1)


def total_cost(results: list[AssessmentResult]) -> float | None:
    """Sum of the reported costs; None if any call did not report one."""
    costs = [r.cost_usd for r in results]
    return None if any(c is None for c in costs) else sum(c for c in costs if c is not None)
