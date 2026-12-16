"""Checks of the draft held-out sets before they are frozen (retrieval experiment plan, section 2).

Nothing here calls a model or the index. Run from backend/:
  uv run python evals/check_heldout_draft.py

H-ret (retrieval_cases_heldout_draft.json): every expected file and section is a real chunk, was
never a label of the v2 or agent set, the second acceptable sections exist in the same file, and
the plan's quotas hold: 60 questions, every source id at least 3 times, at least 12 `multi-`
questions, about two thirds in creator wording.
H-e2e (cases_heldout_draft/*.json + heldout_draft_labels.json): every case file is a valid
EvalCase with draft monetization labels, and every label has a reason and a quote that is verbatim
inside one chunk of its policy file (at least MIN_QUOTE_WORDS words, like a model's citation);
the labels of the sidecar agree with the case files.
Exit code 1 if anything is wrong."""

import json
import re
import sys
from collections import Counter
from pathlib import Path

from music_rights_agent.graph.checks import MIN_QUOTE_WORDS
from music_rights_agent.rag.ingest import load_chunks
from music_rights_agent.schemas.eval import EvalCase
from music_rights_agent.schemas.track import Platform

HERE = Path(__file__).parent
POLICIES = HERE.parent / "data" / "policies"
RET_DRAFT = HERE / "retrieval_cases_heldout_draft.json"
CASES_DIR = HERE / "cases_heldout_draft"
LABELS = HERE / "heldout_draft_labels.json"
DEV_SETS = ("retrieval_cases_v2.json", "retrieval_cases_agent.json")
N_QUESTIONS, MIN_PER_SOURCE, MIN_MULTI = 60, 3, 12
CREATOR_SHARE = (0.6, 0.75)
N_CASES = 8
RET_KEYS = {"id", "question", "expected_source", "expected_section", "why", "wording", "status"}


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def check_ret(sections: dict[str, set[str]], source_of: dict[str, str]) -> list[str]:
    problems: list[str] = []
    items = json.loads(RET_DRAFT.read_text("utf-8"))
    used, dev_ids = set(), set()
    for name in DEV_SETS:
        for raw in json.loads((HERE / name).read_text("utf-8")):
            used.add((raw["expected_source"], raw["expected_section"]))
            dev_ids.add(raw["id"])
    if len(items) != N_QUESTIONS:
        problems.append(f"H-ret has {len(items)} questions, the plan says {N_QUESTIONS}")
    ids = Counter(item["id"] for item in items)
    problems += [f"duplicate id {i}" for i, n in ids.items() if n > 1]
    problems += [f"{i}: id is also a dev-set id" for i in ids if i in dev_ids]
    for item in items:
        name, file, section = item["id"], item["expected_source"], item["expected_section"]
        if not RET_KEYS <= item.keys():
            problems.append(f"{name}: missing {sorted(RET_KEYS - item.keys())}")
        if item.get("status") != "draft":
            problems.append(f"{name}: status is not 'draft'")
        if item.get("wording") not in ("creator", "clause"):
            problems.append(f"{name}: wording must be creator or clause")
        if section not in sections.get(file, set()):
            problems.append(f"{name}: no chunk {file}::{section}")
        if (file, section) in used:
            problems.append(f"{name}: {file}::{section} is a label of v2 or agent")
        for other in item.get("also_acceptable_sections", []):
            if other not in sections.get(file, set()):
                problems.append(f"{name}: no chunk {file}::{other} (also acceptable)")
            if other == section:
                problems.append(f"{name}: also acceptable repeats the expected section")
    per_source = Counter(source_of.get(item["expected_source"], "?") for item in items)
    for source in sorted(set(source_of.values())):
        if per_source[source] < MIN_PER_SOURCE:
            problems.append(f"source {source}: {per_source[source]} questions, "
                            f"need {MIN_PER_SOURCE}")
    multi = sum(item["id"].startswith("multi-") for item in items)
    if multi < MIN_MULTI:
        problems.append(f"{multi} multi- questions, need {MIN_MULTI}")
    creator = sum(item["wording"] == "creator" for item in items) / max(len(items), 1)
    if not CREATOR_SHARE[0] <= creator <= CREATOR_SHARE[1]:
        problems.append(f"creator wording is {creator:.0%}, the plan says about two thirds")
    distinct = len({(i["expected_source"], i["expected_section"]) for i in items})
    print(f"H-ret: {len(items)} questions on {distinct} distinct sections; per source "
          f"{dict(sorted(per_source.items()))}; multi {multi}; creator wording {creator:.0%}")
    return problems


def check_labels(label: dict, where: str, chunks: dict[str, list[str]]) -> list[str]:
    problems = []
    if not label.get("reason"):
        problems.append(f"{where}: no reason")
    quote, file = label.get("quote"), label.get("quote_file")
    if quote is None:
        if label["label"] != "unclear":
            problems.append(f"{where}: a decided label needs a quote")
    elif file not in chunks:
        problems.append(f"{where}: quote_file {file!r} is not a policy file")
    elif len(quote.split()) < MIN_QUOTE_WORDS:
        problems.append(f"{where}: quote has fewer than {MIN_QUOTE_WORDS} words")
    elif not any(squash(quote) in text for text in chunks[file]):
        problems.append(f"{where}: quote is not verbatim inside one chunk of {file}: "
                        f"{quote[:60]!r}")
    if label.get("confidence") not in ("high", "medium", "low"):
        problems.append(f"{where}: confidence must be high, medium or low")
    if label.get("confidence") == "low" and not label.get("review_note"):
        problems.append(f"{where}: a low-confidence label needs a review_note")
    return problems


def check_e2e(chunks: dict[str, list[str]]) -> list[str]:
    problems: list[str] = []
    side = json.loads(LABELS.read_text("utf-8"))["cases"]
    cases = [EvalCase.model_validate_json(p.read_text("utf-8"))
             for p in sorted(CASES_DIR.glob("*.json"))]
    if len(cases) != N_CASES:
        problems.append(f"H-e2e has {len(cases)} cases, the plan says {N_CASES}")
    problems += [f"sidecar has no case file {i}" for i in side if i not in {c.id for c in cases}]
    platforms, tools, checks = set(), set(), 0
    for case in cases:
        if not (CASES_DIR / f"{case.id}.json").exists():
            problems.append(f"{case.id}: file name must be <id>.json")
        if not case.description.startswith("DRAFT"):
            problems.append(f"{case.id}: description must start with DRAFT")
        platforms |= {p.value for p in case.input.target_platforms}
        tools.add(case.input.ai_tool.value)
        for check, exp in case.expected.items():
            checks += 1
            where = f"{case.id}/{check}"
            if exp.monetization_label_status != "draft":
                problems.append(f"{where}: monetization label is not draft")
            if exp.evidence_file is not None and exp.evidence_file not in chunks:
                problems.append(f"{where}: evidence_file {exp.evidence_file!r} does not exist")
            entry = side.get(case.id, {}).get(check)
            if entry is None:
                problems.append(f"{where}: no reason and quote in the sidecar")
                continue
            for key, value in (("verdict", exp.verdict.value),
                               ("monetization", exp.expected_monetization)):
                if entry[key]["label"] != value:
                    problems.append(f"{where}: {key} label differs from the case file")
                problems += check_labels(entry[key], f"{where}/{key}", chunks)
    missing = {p.value for p in Platform} - platforms
    if missing:
        problems.append(f"no case for platform {sorted(missing)}")
    if not {"suno", "udio"} <= tools:
        problems.append("need at least one case per license tool (suno, udio)")
    print(f"H-e2e: {len(cases)} cases, {checks} checks; platforms {sorted(platforms)}")
    return problems


def main() -> None:
    loaded = load_chunks(POLICIES)
    sections: dict[str, set[str]] = {}
    texts: dict[str, list[str]] = {}
    source_of: dict[str, str] = {}
    for doc in loaded:
        file = doc.metadata["file"]
        sections.setdefault(file, set()).add(doc.metadata["section"])
        texts.setdefault(file, []).append(squash(doc.page_content))
        source_of[file] = doc.metadata["source"]
    problems = check_ret(sections, source_of) + check_e2e(texts)
    for problem in problems:
        print("PROBLEM:", problem)
    print("ok" if not problems else f"{len(problems)} problem(s)")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
