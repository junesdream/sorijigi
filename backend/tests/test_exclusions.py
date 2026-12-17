"""Ambiguous labels that are not scored (evals/exclusions.py): reporting.py and safety_metrics.py
skip them and list them apart. No model, no index."""

import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).parents[1] / "evals"))

import reporting  # noqa: E402
from exclusions import excluded_rows, format_excluded, load_exclusions  # noqa: E402
from safety_metrics import compute  # noqa: E402

from music_rights_agent.schemas.eval import EvalCase, EvalOutput, FindingRecord  # noqa: E402
from music_rights_agent.schemas.report import Citation, Finding, Verdict  # noqa: E402

EVALS = Path(__file__).parents[1] / "evals"
FIRST_CASE = EvalCase.model_validate_json(next((EVALS / "cases").glob("*.json")).read_text())


def label(verdict: str, monetization: str) -> dict:
    return {"verdict": verdict, "key_action": "do it", "evidence_file": "spotify.md",
            "expected_monetization": monetization, "monetization_label_status": "draft"}


def case(case_id: str = "h_case") -> EvalCase:
    data = FIRST_CASE.model_dump(mode="json")
    data |= {"id": case_id, "expected": {"spotify": label("allowed", "allowed"),
                                         "deezer": label("allowed", "conditional")}}
    return EvalCase.model_validate(data)


def finding(check: str, verdict: str, monetization: str) -> Finding:
    cite = Citation(chunk_id="a::1", file="spotify.md", url="https://x.test",
                    quote="a quote of enough words here")
    return Finding(check=check, verdict=Verdict(verdict), reasoning="why",
                   monetization=monetization, monetization_note="note", citations=[cite])


def result(run: int = 0, deezer: tuple[str, str] = ("not_allowed", "not_allowed")):
    """Spotify answered as labelled; Deezer answered wrongly on both counts."""
    found = [finding("spotify", "allowed", "allowed"), finding("deezer", *deezer)]
    out = reporting.CaseResult(case(), 1.0, found)
    out.run = run
    return out


def sidecar(tmp_path: Path, **scoring: str) -> Path:
    """A sidecar in the shape of heldout_labels.json; `scoring`: 'deezer.verdict' -> value."""
    checks: dict = {}
    for check in ("spotify", "deezer"):
        entry = {kind: {"label": "x", "reason": "r", "quote": "q", "confidence": "high"}
                 for kind in ("verdict", "monetization")}
        for kind in ("verdict", "monetization"):
            if f"{check}.{kind}" in scoring:
                entry[kind] |= {"ambiguous": True, "scoring": scoring[f"{check}.{kind}"]}
        checks[check] = entry
    path = tmp_path / "labels.json"
    path.write_text(json.dumps({"status": "draft", "cases": {"h_case": checks}}), "utf-8")
    return path


# --- reading the sidecar -------------------------------------------------------------------


def test_no_file_means_nothing_is_excluded() -> None:
    assert load_exclusions(None) == frozenset()


def test_only_labels_marked_excluded_are_read_and_the_rest_of_the_entry_is_ignored(tmp_path):
    path = sidecar(tmp_path, **{"deezer.monetization": "excluded", "spotify.verdict": "excluded"})

    assert load_exclusions(path) == {("h_case", "deezer", "monetization"),
                                     ("h_case", "spotify", "verdict")}


def test_an_unknown_scoring_value_is_an_error_not_a_silent_score(tmp_path) -> None:
    with pytest.raises(ValidationError):
        load_exclusions(sidecar(tmp_path, **{"deezer.verdict": "skip"}))


def test_the_held_out_sidecar_of_the_repository_loads() -> None:
    path = EVALS / "heldout_labels.json"
    if not path.exists():
        pytest.skip("the held-out sidecar is not in this checkout")
    marked = path.read_text("utf-8").count('"scoring": "excluded"')

    assert len(load_exclusions(path)) == marked > 0


# --- reporting.py --------------------------------------------------------------------------


def test_an_excluded_verdict_leaves_the_verdict_rows_but_not_the_monetization_rows() -> None:
    skip = frozenset({("h_case", "deezer", "verdict")})
    rows, money, _ = reporting.score_rows([result()], False, skip)

    assert [r[1] for r in rows] == ["spotify"]
    assert [r[1] for r in money] == ["spotify", "deezer"]


def test_an_excluded_monetization_label_leaves_only_the_monetization_rows() -> None:
    skip = frozenset({("h_case", "deezer", "monetization")})
    rows, money, _ = reporting.score_rows([result()], False, skip)

    assert [r[1] for r in rows] == ["spotify", "deezer"]
    assert [r[1] for r in money] == ["spotify"]


def test_without_exclusions_every_label_is_scored() -> None:
    rows, money, _ = reporting.score_rows([result()], False)

    assert len(rows) == len(money) == 2


def test_the_excluded_answers_are_listed_with_the_proposed_label() -> None:
    skip = frozenset({("h_case", "deezer", "verdict"), ("h_case", "deezer", "monetization")})
    rows = excluded_rows([result(run=1)], skip)

    assert rows == [
        {"id": "h_case", "run": 2, "check": "deezer", "kind": "verdict",
         "proposed_label": "allowed", "actual": "not_allowed"},
        {"id": "h_case", "run": 2, "check": "deezer", "kind": "monetization",
         "proposed_label": "conditional", "actual": "not_allowed"},
    ]
    text = format_excluded(rows)
    assert "h_case #2 | deezer | verdict | proposed allowed | answered not_allowed" in text
    assert format_excluded([]) == ""


def test_the_summary_scores_without_them_and_names_them(capsys) -> None:
    skip = frozenset({("h_case", "deezer", "verdict"), ("h_case", "deezer", "monetization")})
    reporting.print_summary([result()], 1.0, False, "m", "agent", skip)
    out = capsys.readouterr().out

    assert "accuracy: 1/1 = 100%" in out and "monetization_accuracy: 1/1 = 100%" in out
    assert "excluded from scoring (ambiguous labels), 2 answer(s)" in out
    assert "h_case | deezer | allowed | not_allowed | NO" not in out  # not in the verdict table


def test_the_summary_without_exclusions_counts_the_wrong_answer(capsys) -> None:
    reporting.print_summary([result()], 1.0, False, "m", "agent")
    out = capsys.readouterr().out

    assert "accuracy: 1/2 = 50%" in out and "excluded from scoring" not in out


def test_the_multi_run_summary_skips_and_lists_every_run(capsys) -> None:
    skip = frozenset({("h_case", "deezer", "verdict")})
    results = [result(run=0), result(run=1)]
    reporting.print_multi_summary(results, 2, 1.0, False, "m", "agent", skip)
    out = capsys.readouterr().out

    assert "verdict accuracy: mean 100%" in out
    assert "h_case #1 | deezer | verdict" in out and "h_case #2 | deezer | verdict" in out


def test_the_result_file_has_no_excluded_rows_and_lists_them(tmp_path) -> None:
    skip = frozenset({("h_case", "deezer", "verdict")})
    path = tmp_path / "r.json"
    reporting.write_json(path, [result()], model="m", retrieval="agent", runs=1,
                         total_seconds=1.0, confirmed_only=False, exclusions=skip)
    data = json.loads(path.read_text("utf-8"))

    run = data["per_run"][0]
    assert [r["check"] for r in run["verdict_rows"]] == ["spotify"]
    assert [r["check"] for r in run["monetization_rows"]] == ["spotify", "deezer"]
    assert run["verdict_accuracy_pct"] == 100.0
    assert [(e["check"], e["kind"]) for e in data["excluded"]] == [("deezer", "verdict")]
    assert len(data["findings"]) == 2  # the findings themselves are all kept (the judge reads them)


# --- safety_metrics.py ---------------------------------------------------------------------


def test_the_safety_metrics_leave_out_the_same_labels() -> None:
    out = EvalOutput(
        model="m", cases={"h_case": FIRST_CASE.input},
        findings=[FindingRecord(case_id="h_case", run=1, check=f.check, finding=f)
                  for f in result().findings],
    )
    labels = {"h_case": case()}
    everything = compute(out, labels)
    skip = frozenset({("h_case", "deezer", "verdict"), ("h_case", "deezer", "monetization")})
    scored = compute(out, labels, skip)

    assert (str(everything.verdict_accuracy), str(everything.monetization_accuracy)) == ("1/2",) * 2
    assert (str(scored.verdict_accuracy), str(scored.monetization_accuracy)) == ("1/1",) * 2
    assert str(everything.false_permissive_verdict) == "0/2"
    assert str(scored.false_permissive_verdict) == "0/1"
    assert scored.excluded == ["h_case:deezer:verdict", "h_case:deezer:monetization"]
    assert any(line.startswith("excluded (not scored)") for line in scored.lines())
    assert not any(line.startswith("excluded") for line in everything.lines())
