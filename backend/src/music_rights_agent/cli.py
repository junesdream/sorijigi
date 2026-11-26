"""Run the graph on one case file: python -m music_rights_agent.cli <case.json>"""

import argparse
import asyncio
from datetime import UTC, datetime
from pathlib import Path

from music_rights_agent.graph.builder import build_graph
from music_rights_agent.rag.ingest import build_index
from music_rights_agent.schemas.eval import EvalCase
from music_rights_agent.schemas.report import Finding


def print_finding(finding: Finding) -> None:
    print(f"\n[{finding.check}] {finding.verdict.value}")
    for action in finding.required_actions:
        print(f"  action: {action}")
    print(f"  reasoning: {finding.reasoning}")
    for c in finding.citations:
        print(f"  cite: {c.chunk_id} ({c.url})\n        \"{c.quote}\"")


async def run(case: EvalCase) -> None:
    thread_id = f"{case.id}-{datetime.now(UTC):%Y%m%dT%H%M%S}"
    async with build_graph() as graph:
        state = await graph.ainvoke(
            {"track": case.input}, config={"configurable": {"thread_id": thread_id}}
        )
    for finding in state.get("findings", []):
        print_finding(finding)
    for error in state.get("errors", []):
        print(f"\nerror: {error}")
    print(f"\nthread_id: {thread_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path, help="path to an evals/cases/*.json file")
    args = parser.parse_args()
    case = EvalCase.model_validate_json(args.case.read_text(encoding="utf-8"))
    build_index()  # no-op when the policies are unchanged
    asyncio.run(run(case))


if __name__ == "__main__":
    main()
