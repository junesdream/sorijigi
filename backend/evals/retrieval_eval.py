"""Retrieval eval: does the expected policy file (and section) appear among the top results?

Two question sets: P1 (retrieval_cases.json, easy: questions use the clause wording) and v2
(retrieval_cases_v2.json, hard: creator wording, several platforms with similar rules).
Two modes:
  filtered    like a check node: search_policy(question, sources) with its own default k
              (4 for one source, 2 per source for several, merged and sorted). The sources are
              the case's `sources` (P1) or the `source` of the expected file's front matter (v2).
  unfiltered  one similarity search over ALL policy chunks, no source filter, k = 4 (the
              single-source default of the retriever).
Metrics per set and mode: hit@1 and hit@3 on the file, and on file + section (only for cases
that have an expected_section; P1 has none). A hit@k looks at the first k returned chunks.
Measures only: the retriever is not changed. Calls the embedding model once per search.

Run from backend/: uv run python evals/retrieval_eval.py
Writes evals/results/retrieval_eval.csv (one row per case and mode) and prints the summary.
"""

import csv
import json
from dataclasses import dataclass
from pathlib import Path

import frontmatter
from retrieval_metrics import fraction, hit, rank_of

from music_rights_agent.config import get_settings
from music_rights_agent.rag.ingest import build_index
from music_rights_agent.rag.retriever import K_SINGLE_SOURCE, search_policy
from music_rights_agent.rag.store import get_store

HERE = Path(__file__).parent
CSV_PATH = HERE / "results" / "retrieval_eval.csv"
MODES = ("filtered", "unfiltered")
KS = (1, 3)
FIELDS = ["set", "mode", "id", "question", "sources", "expected_file", "expected_section",
          "top1_file", "top1_section", "top3", "file_rank", "section_rank", "file_hit1",
          "file_hit3", "section_hit1", "section_hit3", "top1_score"]


@dataclass
class Case:
    set: str
    id: str
    question: str
    sources: list[str]  # the filter of the "filtered" mode
    expected_file: str
    expected_section: str | None


def source_ids(policies_dir: Path) -> dict[str, str]:
    """file name -> `source` of its front matter (the id the nodes filter on)."""
    return {p.name: frontmatter.load(p).metadata["source"] for p in policies_dir.glob("*.md")}


def load_cases(policies_dir: Path) -> list[Case]:
    source_of = source_ids(policies_dir)
    cases = []
    for n, raw in enumerate(json.loads((HERE / "retrieval_cases.json").read_text("utf-8")), 1):
        cases.append(Case("p1", f"p1-{n:02d}", raw["question"], raw["sources"],
                          raw["expected_file"], None))
    for raw in json.loads((HERE / "retrieval_cases_v2.json").read_text("utf-8")):
        file = raw["expected_source"]
        cases.append(Case("v2", raw["id"], raw["question"], [source_of[file]], file,
                          raw["expected_section"]))
    return cases


def retrieve(case: Case, mode: str) -> list[tuple[str, str, float]]:
    """(file, section, score) of the returned chunks, best first."""
    if mode == "filtered":
        hits = search_policy(case.question, case.sources)  # default k, exactly like a node
    else:
        hits = get_store().similarity_search_with_relevance_scores(
            case.question, k=K_SINGLE_SOURCE
        )
        hits = sorted(hits, key=lambda hit: hit[1], reverse=True)
    return [(doc.metadata["file"], doc.metadata["section"], score) for doc, score in hits]


def run_case(case: Case, mode: str) -> dict:
    results = retrieve(case, mode)
    file_rank = rank_of(results, case.expected_file)
    section = case.expected_section
    sec_rank = rank_of(results, case.expected_file, section) if section else None
    row = {
        "set": case.set, "mode": mode, "id": case.id, "question": case.question,
        "sources": "+".join(case.sources) if mode == "filtered" else "all",
        "expected_file": case.expected_file, "expected_section": case.expected_section or "",
        "top1_file": results[0][0], "top1_section": results[0][1],
        "top3": " | ".join(f"{f}::{s}" for f, s, _ in results[:3]),
        "file_rank": file_rank or "", "section_rank": sec_rank or "",
        "top1_score": round(results[0][2], 4),
    }
    for k in KS:
        row[f"file_hit{k}"] = hit(file_rank, k)
        row[f"section_hit{k}"] = hit(sec_rank, k) if case.expected_section else ""
    return row


def summary(rows: list[dict]) -> str:
    keys = ["file_hit1", "file_hit3", "section_hit1", "section_hit3"]
    lines = ["| set | mode | n | file hit@1 | file hit@3 | file+section hit@1 "
             "| file+section hit@3 |", "|---|---|---|---|---|---|---|"]
    for name in ("p1", "v2"):
        for mode in MODES:
            part = [r for r in rows if r["set"] == name and r["mode"] == mode]
            cells = [fraction([r[key] for r in part]) for key in keys]
            lines.append(f"| {name} | {mode} | {len(part)} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def misses(rows: list[dict]) -> str:
    """Cases whose expected file is not in the top 3 (and v2 cases whose section is not)."""
    lines = []
    for r in rows:
        file_miss = not r["file_hit3"]
        section_miss = r["section_hit3"] == 0
        if file_miss or section_miss:
            kind = "file" if file_miss else "section"
            lines.append(f"- [{r['set']} / {r['mode']}] {r['id']} (no {kind} in top 3): "
                         f"expected {r['expected_file']}::{r['expected_section'] or '-'} | "
                         f"top 3: {r['top3']}")
    return "\n".join(lines) or "(none)"


def main() -> None:
    result = build_index()
    print(f"index: {'rebuilt' if result.rebuilt else 'up to date'}")
    cases = load_cases(get_settings().policies_dir)
    rows = [run_case(case, mode) for mode in MODES for case in cases]
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(cases)} cases x {len(MODES)} modes -> {CSV_PATH.relative_to(HERE.parent)}\n")
    print(summary(rows))
    print("\nMisses:\n" + misses(rows))


if __name__ == "__main__":
    main()
