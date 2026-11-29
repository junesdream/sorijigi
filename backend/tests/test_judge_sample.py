"""evals/judge_sample.py: the blind validation sample and the human-vs-judge agreement.

No API calls and no Chroma: chunk texts are passed in.
"""

import json
import sys
from pathlib import Path

import pytest

from music_rights_agent.schemas.eval import EvalOutput, FindingRecord
from music_rights_agent.schemas.judge import JudgedFinding, JudgeReport, JudgeVerdict
from music_rights_agent.schemas.report import Citation, Finding
from music_rights_agent.schemas.track import TrackInput

sys.path.insert(0, str(Path(__file__).parents[1] / "evals"))

import judge_sample as js  # noqa: E402

CHUNK_TEXT = "Line one of the policy.\n\nLine two of the policy."
REASON = "SECRET-JUDGE-REASON"
CLAIM = "SECRET-JUDGE-CLAIM"
TRACK = TrackInput(
    title="Song", artist="Artist", ai_tool="suno", plan_at_generation="pro", monetize=True,
    target_platforms=["spotify", "youtube_music_cid"], distributor="amuse", notes="a note",
)


def verdict(decision: bool, reasoning: bool = True) -> JudgeVerdict:
    return JudgeVerdict(decision_grounded=decision, reasoning_grounded=reasoning,
                        quotes_relevant=True, reason=REASON,
                        unsupported_claims=[] if reasoning else [CLAIM])


def finding(check: str) -> Finding:
    cite = Citation(chunk_id="s::1", file="s.md", url="https://s", quote="Line one of the policy.")
    return Finding(check=check, verdict="allowed", reasoning="Because the policy says so.",
                   monetization="allowed", monetization_note="No limit.", citations=[cite])


def report(
    grounded: int = 8, not_grounded: int = 8, broken: int = 1, check: str = "spotify",
    reasoning: bool | None = None,
) -> JudgeReport:
    """`reasoning`: the reasoning_grounded of every finding; None = same as the decision."""
    results = [
        JudgedFinding(
            case_id=f"case{i:02d}", run=1, check=check,
            judge=verdict(i < grounded, (i < grounded) if reasoning is None else reasoning),
        )
        for i in range(grounded + not_grounded)
    ]
    results += [JudgedFinding(case_id=f"err{i}", run=1, check=check, error="boom")
                for i in range(broken)]
    return JudgeReport(judge_model="j/m", source_file="r.json", source_model="a/m",
                       retrieval="agent", skipped_stopped_checks=0, summary={}, results=results)


def output_for(rep: JudgeReport) -> EvalOutput:
    records = [FindingRecord(case_id=r.case_id, run=r.run, check=r.check, finding=finding(r.check))
               for r in rep.results]
    return EvalOutput(model="a/m", cases={r.case_id: TRACK for r in rep.results},
                      findings=records)


def grounded_of(items) -> list[bool]:
    return [i.judge.decision_grounded for i in items]


# --- the sample ----------------------------------------------------------------------------


def test_the_sample_has_five_grounded_and_five_not_grounded_findings() -> None:
    items = js.select(report())
    assert len(items) == 10 and grounded_of(items).count(True) == 5
    assert all(i.judge is not None for i in items)  # findings the judge failed on are not used


def test_the_same_seed_gives_the_same_sample_another_seed_another_one() -> None:
    rep = report()
    assert js.select(rep, seed=1) == js.select(rep, seed=1)
    assert js.select(rep, seed=1) != js.select(rep, seed=2)


def test_the_order_does_not_group_the_judges_answers() -> None:
    rep = report()
    orders = [grounded_of(js.select(rep, seed=s)) for s in range(10)]
    assert any(o != sorted(o, reverse=True) and o != sorted(o) for o in orders)


def test_the_sample_is_split_by_the_decision_not_by_the_reasoning() -> None:
    items = js.select(report(reasoning=False))  # reasoning is "not grounded" everywhere
    assert grounded_of(items).count(True) == 5 and len(items) == 10


def test_a_small_group_is_taken_whole() -> None:
    assert len(js.select(report(grounded=2, not_grounded=7))) == 7


# --- the validation file -------------------------------------------------------------------


def render(check: str = "spotify") -> str:
    rep = report(check=check)
    return js.render_validation(js.select(rep), output_for(rep), {"s::1": CHUNK_TEXT})


def test_the_file_shows_track_finding_and_chunk_text_but_not_the_judge() -> None:
    text = render()
    assert text.count("## Item ") == 10
    assert "monetize: yes" in text and "plan: pro" in text and 'notes: "a note"' in text
    assert "verdict: allowed" in text and "Because the policy says so." in text
    assert "> Line one of the policy.\n>\n> Line two of the policy." in text
    assert REASON not in text and CLAIM not in text and "unsupported" not in text.lower()


def test_every_item_ends_with_empty_answer_lines() -> None:
    text = render()
    assert text.count("\nhuman_grounded: \nnote: \n") == 10


def test_the_distributor_is_shown_only_for_the_content_id_check() -> None:
    assert "distributor" not in render("spotify")
    assert "distributor: amuse" in render("youtube_music_cid")


def test_a_report_that_does_not_match_the_results_is_rejected() -> None:
    rep = report()
    other = output_for(report(grounded=1, not_grounded=1, broken=0))
    with pytest.raises(SystemExit, match="do not match"):
        js.render_validation(js.select(rep), other, {})


# --- the answers and the agreement ---------------------------------------------------------


def answered(text: str, answers: list[str]) -> str:
    """Fill the `human_grounded:` lines in order."""
    empty = "human_grounded: \nnote: \n"
    for n, word in enumerate(answers):
        text = text.replace(empty, f"human_grounded: {word}\nnote: n{n}\n", 1)
    return text


def test_the_answers_are_read_back_per_item() -> None:
    items = js.select(report())
    words = ["yes", "NO", " ja ", "nein", "", "maybe", "y", "n", "true", "false"]
    parsed = js.parse_answers(answered(render(), words))
    assert [a.key for a in parsed] == [(i.case_id, i.run, str(i.check)) for i in items]
    assert [a.grounded for a in parsed] == [True, False, True, False, None, None,
                                            True, False, True, False]
    assert parsed[0].note == "n0"


def test_the_agreement_counts_both_directions_and_names_the_disagreements() -> None:
    rep = report()
    items = js.select(rep)
    # The human follows the judge except for the first two items.
    words = ["no" if i.judge.decision_grounded else "yes" for i in items[:2]]
    words += ["yes" if i.judge.decision_grounded else "no" for i in items[2:]]
    result = js.agreement(rep, js.parse_answers(answered(render(), words)))
    assert (result["scored"], result["agree"], result["agreement"]) == (10, 8, 0.8)
    assert result["judge_grounded_human_not"] + result["judge_not_grounded_human_grounded"] == 2
    assert len(result["disagreements"]) == 2
    assert 0 < result["kappa"] < 1


def test_the_human_is_compared_with_the_decision_not_with_the_reasoning() -> None:
    rep = report(reasoning=False)  # the judge calls every reasoning not grounded
    words = ["yes" if i.judge.decision_grounded else "no" for i in js.select(rep)]
    result = js.agreement(rep, js.parse_answers(answered(render(), words)))
    assert result["agreement"] == 1.0 and result["kappa"] == 1.0


def test_a_report_of_the_old_single_grounded_rubric_is_rejected(tmp_path) -> None:
    old = report().model_dump()
    for r in old["results"]:
        if r["judge"]:
            r["judge"] = {"grounded": True, "unsupported_claims": [], "quotes_relevant": True,
                          "reason": "old"}
    path = tmp_path / "old.json"
    path.write_text(json.dumps(old), "utf-8")
    with pytest.raises(SystemExit, match="old single"):
        js.load_report(path)


def test_unanswered_items_are_not_scored() -> None:
    result = js.agreement(report(), js.parse_answers(render()))
    assert (result["scored"], result["unanswered"], result["kappa"]) == (0, 10, None)


def test_a_perfect_match_has_kappa_one() -> None:
    rep = report()
    words = ["yes" if i.judge.decision_grounded else "no" for i in js.select(rep)]
    result = js.agreement(rep, js.parse_answers(answered(render(), words)))
    assert result["agreement"] == 1.0 and result["kappa"] == 1.0 and not result["disagreements"]


# --- the command line ----------------------------------------------------------------------


def write_report(tmp_path) -> Path:
    path = tmp_path / "judge_report.json"
    path.write_text(report().model_dump_json(), "utf-8")
    return path


def run_main(monkeypatch, *args: str) -> None:
    monkeypatch.setattr(sys, "argv", ["judge_sample.py", *args])
    js.main()


def test_answered_items_are_not_overwritten_without_force(tmp_path, monkeypatch) -> None:
    validation = tmp_path / "v.md"
    validation.write_text(answered(render(), ["yes"] * 10), "utf-8")
    with pytest.raises(SystemExit, match="already has human answers"):
        run_main(monkeypatch, "--report", str(write_report(tmp_path)),
                 "--validation", str(validation))
    assert "human_grounded: yes" in validation.read_text("utf-8")  # untouched


def test_score_prints_the_agreement(tmp_path, monkeypatch, capsys) -> None:
    rep = report()
    words = ["yes" if i.judge.decision_grounded else "no" for i in js.select(rep)]
    validation = tmp_path / "v.md"
    validation.write_text(answered(render(), words), "utf-8")
    run_main(monkeypatch, "--score", "--report", str(write_report(tmp_path)),
             "--validation", str(validation))
    assert "agreement: 10/10 = 100%" in capsys.readouterr().out
