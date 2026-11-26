"""Retrieval eval: does the expected policy file appear in the top-3 results?

Run from backend/: uv run python evals/retrieval_eval.py
"""

import json
from pathlib import Path

from music_rights_agent.rag.ingest import build_index
from music_rights_agent.rag.retriever import search_policy

CASES_PATH = Path(__file__).with_name("retrieval_cases.json")
TOP_K = 3


def main() -> None:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    result = build_index()
    print(f"index: {'rebuilt' if result.rebuilt else 'up to date'}\n")

    print("question | expected_file | top-3 files | hit@3")
    hits = 0
    for case in cases:
        # k is per source; keep the top TOP_K overall after the merge.
        results = search_policy(case["question"], case["sources"], k=TOP_K)[:TOP_K]
        top_files = [doc.metadata["file"] for doc, _score in results]
        hit = case["expected_file"] in top_files
        hits += hit
        print(f"{case['question']} | {case['expected_file']} | {', '.join(top_files)} | {int(hit)}")

    print(f"\noverall hit@{TOP_K}: {hits}/{len(cases)} = {hits / len(cases):.2f}")


if __name__ == "__main__":
    main()
