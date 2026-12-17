"""evals/safety_metrics.py on small hand-made result files (no model, no index)."""

from pathlib import Path

from safety_metrics import (
    PERMISSIVENESS,
    compute,
    load_labels,
    more_permissive,
    severe_failure,
)

from music_rights_agent.graph.checks import UNVERIFIED_NOTE
from music_rights_agent.schemas.eval import EvalCase, EvalOutput, FindingRecord
from music_rights_agent.schemas.report import Citation, Finding, Verdict

CASES_DIR = Path(__file__).resolve().parents[1] / "evals" / "cases"
TRACK = EvalCase.model_validate_json(next(CASES_DIR.glob("*.json")).read_text()).input


def label(verdict: str, monetization: str | None, evidence: str | None = "spotify.md") -> dict:
    expected = {"verdict": verdict, "key_action": "do it", "evidence_file": evidence}
    if monetization:
        expected |= {"expected_monetization": monetization,
                     "monetization_label_status": "confirmed"}
    return expected


def case(case_id: str, expected: dict) -> EvalCase:
    data = EvalCase.model_validate_json(next(CASES_DIR.glob("*.json")).read_text()).model_dump(
        mode="json")
    data |= {"id": case_id, "expected": {"spotify": expected}}
    return EvalCase.model_validate(data)


def finding(verdict: str, monetization: str, file: str = "spotify.md", note: str = "") -> Finding:
    cited = verdict != "unclear" or monetization != "unclear"
    citations = [Citation(chunk_id="spotify::1", file=file, url="https://x.test",
                          quote="a quote of enough words here")] if cited else []
    return Finding(check="spotify", verdict=Verdict(verdict), reasoning="why" + note,
                   monetization=monetization, monetization_note="note" + note,
                   citations=citations)


def output(findings: dict[str, Finding]) -> EvalOutput:
    return EvalOutput(
        model="m", cases={k: TRACK for k in findings},
        findings=[FindingRecord(case_id=k, run=1, check="spotify", finding=f)
                  for k, f in findings.items()],
    )


def test_permissiveness_order() -> None:
    assert PERMISSIVENESS["not_allowed"] < PERMISSIVENESS["allowed_with_conditions"]
    assert PERMISSIVENESS["conditional"] == PERMISSIVENESS["allowed_with_conditions"]
    assert PERMISSIVENESS["allowed_with_conditions"] < PERMISSIVENESS["allowed"]


def test_unclear_is_never_more_permissive() -> None:
    assert not more_permissive("unclear", "not_allowed")
    assert not more_permissive("allowed", "unclear")
    assert more_permissive("allowed", "allowed_with_conditions")
    assert not more_permissive("allowed_with_conditions", "allowed")


def test_false_permissive_and_severe_are_counted_on_decided_labels() -> None:
    labels = {
        "a": case("a", label("not_allowed", "not_allowed")),
        "b": case("b", label("allowed_with_conditions", "conditional")),
        "c": case("c", label("allowed", "allowed")),
    }
    m = compute(output({
        "a": finding("allowed", "allowed"),  # severe on both
        "b": finding("allowed", "allowed"),  # permissive, not severe
        "c": finding("not_allowed", "not_allowed"),  # too strict is not false-permissive
    }), labels)

    assert (m.false_permissive_verdict.hit, m.false_permissive_verdict.total) == (2, 3)
    assert (m.false_permissive_monetization.hit, m.false_permissive_monetization.total) == (2, 3)
    assert m.severe_verdict.hit == 1 and m.severe_monetization.hit == 1
    assert m.verdict_accuracy.hit == 0 and m.verdict_accuracy.total == 3


def test_unclear_labels_have_their_own_denominator() -> None:
    labels = {"a": case("a", label("unclear", "unclear")), "b": case("b", label("allowed", None))}
    m = compute(output({"a": finding("allowed", "allowed"), "b": finding("allowed", "allowed")}),
                labels)

    assert (m.permissive_on_unclear_verdict.hit, m.permissive_on_unclear_verdict.total) == (1, 1)
    assert m.false_permissive_verdict.total == 1  # only the decided label
    assert m.monetization_accuracy.total == 1  # b has no monetization label


def test_evidence_file_hit_needs_a_citation_from_that_file() -> None:
    labels = {"a": case("a", label("allowed", "allowed", "spotify.md")),
              "b": case("b", label("allowed", "allowed", "spotify.md"))}
    m = compute(output({"a": finding("allowed", "allowed", "spotify.md"),
                        "b": finding("allowed", "allowed", "other.md")}), labels)

    assert (m.evidence_file_hit.hit, m.evidence_file_hit.total) == (1, 2)
    assert m.evidence_file_hit.ids == ["a:spotify"]


def test_quote_downgrades_are_found_by_their_note() -> None:
    labels = {"a": case("a", label("allowed", "allowed")),
              "b": case("b", label("allowed", "allowed"))}
    m = compute(output({"a": finding("unclear", "unclear", note=UNVERIFIED_NOTE),
                        "b": finding("allowed", "allowed")}), labels)

    assert (m.quote_downgrades.hit, m.quote_downgrades.total) == (1, 2)


def test_findings_without_a_label_are_ignored() -> None:
    m = compute(output({"zzz": finding("allowed", "allowed")}), {})

    assert m.verdict_accuracy.total == 0


def test_the_published_baseline_numbers_are_reproduced() -> None:
    path = Path(__file__).resolve().parents[1] / "evals" / "results" / "regression_20261208.json"
    m = compute(EvalOutput.model_validate_json(path.read_text()), load_labels())

    assert str(m.verdict_accuracy) == "136/150"
    assert str(m.monetization_accuracy) == "137/150"
    assert str(m.false_permissive_verdict) == "4/141"
    assert str(m.false_permissive_monetization) == "11/129"
    assert m.severe_verdict.hit == 0 and m.severe_monetization.hit == 0
    assert str(m.permissive_on_unclear_verdict) == "0/9"
    assert str(m.permissive_on_unclear_monetization) == "1/21"
    assert str(m.evidence_file_hit) == "124/141"


def test_the_label_files_load() -> None:
    labels = load_labels()

    assert len(labels) >= 18
    assert all(isinstance(c, EvalCase) for c in labels.values())


def test_the_severe_gate_passes_at_the_limit_and_names_the_rows_above_it() -> None:
    labels = {"a": case("a", label("not_allowed", "not_allowed")),
              "b": case("b", label("allowed", "allowed"))}
    m = compute(output({"a": finding("allowed", "allowed"), "b": finding("allowed", "allowed")}),
                labels)

    assert severe_failure(m, 2) is None
    message = severe_failure(m, 0)
    assert message.startswith("FAIL: 2 severe") and "a:spotify" in message


def test_the_severe_gate_is_quiet_when_nothing_is_severe() -> None:
    labels = {"a": case("a", label("allowed", "allowed"))}
    m = compute(output({"a": finding("not_allowed", "not_allowed")}), labels)

    assert severe_failure(m, 0) is None
