"""Retrieval eval: does the expected policy file (and section) appear among the top results?

Three question sets:
  p1     retrieval_cases.json: 10 easy questions, written close to the clause wording.
  v2     retrieval_cases_v2.json: 20 hard questions in creator wording (several platforms similar).
  agent  retrieval_cases_agent.json: 10 queries the check agents really wrote (P8.2a log), each
         with the sources of its node and the section that answers it. Not a random sample: they
         come from checks that had a wrong or unstable monetization verdict.
Two source modes:
  filtered    like a check node: search_policy(question, sources) with its own default k (4 for
              one source, 2 per source for several, merged and sorted). The sources are the case's
              `sources` (p1, agent) or the `source` of the expected file's front matter (v2).
  unfiltered  one search over ALL policy chunks, no source filter, k = 4.
Two retrieval modes (setting RETRIEVAL_MODE): vector (embeddings) and hybrid (BM25 + embeddings,
fused). Metrics per set and mode: hit@1 and hit@3 on the file, and on file + section (only for
cases with an expected_section; p1 has none). A hit@k looks at the first k returned chunks.
Calls the embedding model once per search.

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
from music_rights_agent.rag.retriever import K_SINGLE_SOURCE, hybrid_search, search_policy
from music_rights_agent.rag.store import get_store

HERE = Path(__file__).parent
CSV_PATH = HERE / "results" / "retrieval_eval.csv"
SETS = ("p1", "v2", "agent")
FILTERS = ("filtered", "unfiltered")
RETRIEVALS = ("vector", "hybrid")
KS = (1, 3)
FIELDS = ["set", "filter", "retrieval", "id", "question", "sources", "expected_file",
          "expected_section", "top1_file", "top1_section", "top3", "file_rank", "section_rank",
          "file_hit1", "file_hit3", "section_hit1", "section_hit3", "top1_score"]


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


def read(name: str) -> list[dict]:
    return json.loads((HERE / name).read_text("utf-8"))


def load_cases(policies_dir: Path) -> list[Case]:
    source_of = source_ids(policies_dir)
    cases = [
        Case("p1", f"p1-{n:02d}", raw["question"], raw["sources"], raw["expected_file"], None)
        for n, raw in enumerate(read("retrieval_cases.json"), 1)
    ]
    for raw in read("retrieval_cases_v2.json"):
        file = raw["expected_source"]
        cases.append(Case("v2", raw["id"], raw["question"], [source_of[file]], file,
                          raw["expected_section"]))
    for raw in read("retrieval_cases_agent.json"):
        cases.append(Case("agent", raw["id"], raw["query"], raw["sources"],
                          raw["expected_source"], raw["expected_section"]))
    return cases


def retrieve(case: Case, source_filter: str, retrieval: str) -> list[tuple[str, str, float]]:
    """(file, section, score) of the returned chunks, best first."""
    if source_filter == "filtered":
        hits = search_policy(case.question, case.sources, mode=retrieval)  # default k, like a node
    elif retrieval == "hybrid":
        hits = hybrid_search(case.question, None, K_SINGLE_SOURCE)
    else:
        hits = get_store().similarity_search_with_relevance_scores(
            case.question, k=K_SINGLE_SOURCE
        )
        hits = sorted(hits, key=lambda found: found[1], reverse=True)
    return [(doc.metadata["file"], doc.metadata["section"], score) for doc, score in hits]


def run_case(case: Case, source_filter: str, retrieval: str) -> dict:
    results = retrieve(case, source_filter, retrieval)
    file_rank = rank_of(results, case.expected_file)
    section = case.expected_section
    sec_rank = rank_of(results, case.expected_file, section) if section else None
    row = {
        "set": case.set, "filter": source_filter, "retrieval": retrieval, "id": case.id,
        "question": case.question,
        "sources": "+".join(case.sources) if source_filter == "filtered" else "all",
        "expected_file": case.expected_file, "expected_section": section or "",
        "top1_file": results[0][0], "top1_section": results[0][1],
        "top3": " | ".join(f"{f}::{s}" for f, s, _ in results[:3]),
        "file_rank": file_rank or "", "section_rank": sec_rank or "",
        "top1_score": round(results[0][2], 4),
    }
    for k in KS:
        row[f"file_hit{k}"] = hit(file_rank, k)
        row[f"section_hit{k}"] = hit(sec_rank, k) if section else ""
    return row


def summary(rows: list[dict]) -> str:
    keys = ["file_hit1", "file_hit3", "section_hit1", "section_hit3"]
    lines = ["| set | filter | retrieval | n | file hit@1 | file hit@3 | file+section hit@1 "
             "| file+section hit@3 |", "|---|---|---|---|---|---|---|---|"]
    for name in SETS:
        for source_filter in FILTERS:
            for retrieval in RETRIEVALS:
                part = [r for r in rows if (r["set"], r["filter"], r["retrieval"])
                        == (name, source_filter, retrieval)]
                cells = [fraction([r[key] for r in part]) for key in keys]
                lines.append(f"| {name} | {source_filter} | {retrieval} | {len(part)} | "
                             + " | ".join(cells) + " |")
    return "\n".join(lines)


def changes(rows: list[dict]) -> str:
    """Cases where the rank of the expected section (file for p1) differs: vector vs hybrid."""
    by_key = {(r["set"], r["filter"], r["id"], r["retrieval"]): r for r in rows}
    lines = []
    for (name, source_filter, case_id, retrieval), vec in by_key.items():
        if retrieval != "vector":
            continue
        hyb = by_key[(name, source_filter, case_id, "hybrid")]
        level = "section_rank" if vec["expected_section"] else "file_rank"
        if vec[level] != hyb[level]:
            lines.append(f"- [{name} / {source_filter}] {case_id}: vector rank "
                         f"{vec[level] or '>top'} -> hybrid rank {hyb[level] or '>top'}")
    return "\n".join(lines) or "(none)"


def main() -> None:
    result = build_index()
    print(f"index: {'rebuilt' if result.rebuilt else 'up to date'}")
    cases = load_cases(get_settings().policies_dir)
    rows = [run_case(case, source_filter, retrieval)
            for retrieval in RETRIEVALS for source_filter in FILTERS for case in cases]
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(cases)} cases x {len(FILTERS)} filters x {len(RETRIEVALS)} retrievals "
          f"-> {CSV_PATH.relative_to(HERE.parent)}\n")
    print(summary(rows))
    print("\nRank changes, vector -> hybrid (rank of the expected section; file for p1):\n"
          + changes(rows))


if __name__ == "__main__":
    main()
