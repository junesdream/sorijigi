"""Validate the LLM judge against a human: a blind sample, then the agreement.

1. `judge_sample.py` picks 5 findings the judge called grounded and 5 it did not (fixed seed,
   mixed order) from a judge report (`judge.py --output`) and writes evals/results/
   judge_validation.md: track facts, the finding text and the full cited chunk text per item,
   then empty `human_grounded:` and `note:` lines. The judge's answer is NOT shown.
2. Fill in `human_grounded: yes|no` for every item (grounded = verdict, monetization, required
   actions and conditions all follow from the cited text and the track facts).
3. `judge_sample.py --score` compares your answers with the judge's and shows where they differ.
Run from backend/:
  uv run python evals/judge_sample.py [--report R] [--results F] [--seed N] [--output M] [--force]
  uv run python evals/judge_sample.py --score [--report R] [--validation M]
"""

import argparse
import random
import re
from dataclasses import dataclass
from pathlib import Path

from judge import load_output
from judge_prompt import format_finding

from music_rights_agent.rag.store import get_chunk_texts
from music_rights_agent.schemas.eval import EvalOutput, FindingRecord
from music_rights_agent.schemas.judge import JudgedFinding, JudgeReport
from music_rights_agent.schemas.track import TrackInput

RESULTS = Path(__file__).parent / "results"
SEED = 42
PER_GROUP = 5
YES, NO = {"yes", "y", "true", "1", "ja"}, {"no", "n", "false", "0", "nein"}
INSTRUCTIONS = """\
For every item decide: is the finding **grounded**? Yes only if the verdict, the monetization
value, every required action and every monetization condition follow from the cited chunk text
together with the track facts. No if any of them rests on something the cited text does not say.
Judge only against the text shown, not from outside knowledge. Write `yes` or `no` after
`human_grounded:` and, if you like, a short reason after `note:`.
"""
HEADING = re.compile(r"^## Item (\d+): (\S+) / (\S+) \(run (\d+)\)$", re.MULTILINE)


def key_of(item: JudgedFinding | FindingRecord) -> tuple[str, int, str]:
    return item.case_id, item.run, str(item.check)


def select(
    report: JudgeReport, seed: int = SEED, per_group: int = PER_GROUP
) -> list[JudgedFinding]:
    """per_group judged-grounded and per_group judged-not-grounded findings, in mixed order."""
    answered = sorted((r for r in report.results if r.judge), key=key_of)
    groups = [[r for r in answered if r.judge.grounded == g] for g in (True, False)]
    rng = random.Random(seed)
    picked = [r for group in groups for r in rng.sample(group, min(per_group, len(group)))]
    rng.shuffle(picked)  # the order must not reveal the judge's answer
    return picked


def track_summary(track: TrackInput, check: str) -> str:
    parts = [
        f"{track.title} by {track.artist}",
        f"AI tool: {track.ai_tool.value}"
        + (f" ({track.ai_tool_other_name})" if track.ai_tool_other_name else ""),
        f"plan: {track.plan_at_generation.value}",
        f"official download: {track.official_download}",
        f"remix: {track.is_remix}",
        f"AI parts: {', '.join(p.value for p in track.ai_parts) or '-'}",
        f"human parts: {', '.join(p.value for p in track.human_parts) or '-'}",
        f"voice clone of another person: {track.voice_clone_of_other_person}",
        f"AI persona as artist: {track.artist_is_ai_persona}",
        f"publish on: {', '.join(p.value for p in track.target_platforms)}",
        f"monetize: {'yes' if track.monetize else 'no'}",
    ]
    if check == "youtube_music_cid":  # the only check that is told the distributor
        parts.append(f"distributor: {track.distributor.value}")
    if track.notes:
        parts.append(f'notes: "{track.notes}"')
    return "; ".join(parts)


def _quoted(text: str) -> str:
    return "\n".join(f"> {line}" if line else ">" for line in text.splitlines())


def render_item(n: int, record: FindingRecord, track: TrackInput, chunks: dict[str, str]) -> str:
    cited = list(dict.fromkeys(c.chunk_id for c in record.finding.citations))
    files = {c.chunk_id: c.file for c in record.finding.citations}
    chunk_blocks = "\n\n".join(
        f"**{i}** ({files[i]})\n\n{_quoted(chunks.get(i, '(text not available)'))}" for i in cited
    ) or "(no chunks cited)"
    return (
        f"## Item {n}: {record.case_id} / {record.check} (run {record.run})\n\n"
        f"**Track:** {track_summary(track, str(record.check))}\n\n"
        f"**Finding:**\n\n```\n{format_finding(record.finding)}\n```\n\n"
        f"**Cited chunk text:**\n\n{chunk_blocks}\n\n"
        "human_grounded: \nnote: \n"
    )


def render_validation(
    items: list[JudgedFinding], output: EvalOutput, chunks: dict[str, str]
) -> str:
    records = {key_of(r): r for r in output.findings}
    missing = [key_of(i) for i in items if key_of(i) not in records]
    if missing:
        raise SystemExit(f"the report and the results file do not match: no finding for {missing}")
    body = "\n".join(
        render_item(n, records[key_of(item)], output.cases[item.case_id], chunks)
        for n, item in enumerate(items, 1)
    )
    return f"# Judge validation ({len(items)} findings)\n\n{INSTRUCTIONS}\n{body}"


@dataclass
class HumanAnswer:
    key: tuple[str, int, str]
    grounded: bool | None  # None = left empty or not yes/no
    note: str


def parse_answers(text: str) -> list[HumanAnswer]:
    answers = []
    sections = HEADING.split(text)  # [preface, n, case, check, run, body, n, ...]
    for i in range(1, len(sections), 5):
        _, case_id, check, run, body = sections[i : i + 5]
        value = re.search(r"^human_grounded:[ \t]*(.*)$", body, re.MULTILINE)
        note = re.search(r"^note:[ \t]*(.*)$", body, re.MULTILINE)
        word = value.group(1).strip().lower() if value else ""
        grounded = True if word in YES else False if word in NO else None
        text_note = note.group(1).strip() if note else ""
        answers.append(HumanAnswer((case_id, int(run), check), grounded, text_note))
    return answers


def agreement(report: JudgeReport, answers: list[HumanAnswer]) -> dict:
    judged = {key_of(r): r for r in report.results if r.judge}
    scored = [(a, judged[a.key]) for a in answers if a.grounded is not None and a.key in judged]
    both = [(a.grounded, j.judge.grounded) for a, j in scored]
    n = len(both)
    tp = sum(h and j for h, j in both)
    tn = sum(not h and not j for h, j in both)
    fp = sum(not h and j for h, j in both)  # judge grounded, human not
    fn = sum(h and not j for h, j in both)  # judge not grounded, human grounded
    observed = (tp + tn) / n if n else 0.0
    expected = (((tp + fp) * (tp + fn)) + ((tn + fn) * (tn + fp))) / (n * n) if n else 0.0
    kappa = (observed - expected) / (1 - expected) if n and expected < 1 else None
    return {
        "scored": n, "unanswered": len(answers) - n, "agree": tp + tn, "agreement": observed,
        "both_grounded": tp, "both_not_grounded": tn,
        "judge_grounded_human_not": fp, "judge_not_grounded_human_grounded": fn,
        "kappa": kappa,
        "disagreements": [(a, j) for a, j in scored if a.grounded != j.judge.grounded],
    }


def print_agreement(result: dict) -> None:
    n = result["scored"]
    print(f"scored {n} items ({result['unanswered']} unanswered)")
    print(f"agreement: {result['agree']}/{n} = {result['agreement']:.0%}"
          + (f"  Cohen's kappa: {result['kappa']:.2f}" if result["kappa"] is not None else ""))
    print(f"both grounded: {result['both_grounded']}  both not grounded: "
          f"{result['both_not_grounded']}")
    print(f"judge grounded, human not: {result['judge_grounded_human_not']}  "
          f"judge not grounded, human grounded: {result['judge_not_grounded_human_grounded']}")
    print("(5 + 5 by the judge's answer: this is not the judge's overall accuracy)")
    for answer, judged in result["disagreements"]:
        print(f"\nDISAGREE {answer.key[0]} / {answer.key[2]} (run {answer.key[1]}): "
              f"human {'grounded' if answer.grounded else 'not grounded'}"
              f"{' - ' + answer.note if answer.note else ''}\n"
              f"  judge {'grounded' if judged.judge.grounded else 'not grounded'}: "
              f"{judged.judge.reason}")


def _has_answers(path: Path) -> bool:
    if not path.exists():
        return False
    return any(a.grounded is not None for a in parse_answers(path.read_text("utf-8")))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=RESULTS / "judge_report.json")
    parser.add_argument("--results", type=Path,
                        help="the run_cases.py --output file (default: the report's source file)")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--output", "--validation", dest="validation", type=Path,
                        default=RESULTS / "judge_validation.md")
    parser.add_argument("--score", action="store_true", help="compare the human answers")
    parser.add_argument("--force", action="store_true", help="overwrite answered items")
    args = parser.parse_args()
    report = JudgeReport.model_validate_json(args.report.read_text("utf-8"))
    if args.score:
        answers = parse_answers(args.validation.read_text("utf-8"))
        print_agreement(agreement(report, answers))
        return
    if _has_answers(args.validation) and not args.force:
        raise SystemExit(f"{args.validation} already has human answers; --force overwrites them")
    output = load_output(args.results or args.report.parent / report.source_file)
    items = select(report, args.seed)
    wanted = {key_of(i) for i in items}
    cited = [c.chunk_id for r in output.findings if key_of(r) in wanted
             for c in r.finding.citations]
    text = render_validation(items, output, get_chunk_texts(cited) if cited else {})
    args.validation.write_text(text, encoding="utf-8")
    print(f"{len(items)} findings written to {args.validation} (seed {args.seed})")


if __name__ == "__main__":
    main()
