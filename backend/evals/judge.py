"""LLM-as-judge: is every finding of an eval run grounded in the text it cites?

Reads a file written by `run_cases.py --output` (it must contain the finding texts), gives the
judge one finding at a time with the cited chunk text, and reports per finding: decision
grounded (verdict, monetization, actions, conditions), reasoning grounded (reasoning and notes),
unsupported claims, quotes relevant, reason. The judge (JUDGE_MODEL, default Anthropic Sonnet
through OpenRouter) never sees the expected labels. Findings of stopped or failed checks are
skipped. Run from backend/:
  uv run python evals/judge.py <result.json> [--output <judge.json>] [--limit N]
"""

import argparse
import asyncio
from pathlib import Path

from judge_prompt import JUDGE_SYSTEM_PROMPT, build_judge_message
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import ValidationError

from music_rights_agent.config import get_settings
from music_rights_agent.graph.usage import record_usage
from music_rights_agent.llm import get_judge_llm
from music_rights_agent.rag.store import get_chunk_texts
from music_rights_agent.schemas.eval import EvalOutput, FindingRecord
from music_rights_agent.schemas.judge import JudgedFinding, JudgeReport, JudgeVerdict

CONCURRENCY = 4
# Not "function_calling": it forces tool_choice, which Claude Sonnet 5.5 rejects (HTTP 400
# "tool_choice: type tool and any are not supported for this model"). json_schema works.
STRUCTURED_METHOD = "json_schema"


def load_output(path: Path) -> EvalOutput:
    try:
        return EvalOutput.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        raise SystemExit(
            f"{path} has no finding texts (written by an older run_cases.py?). Run "
            f"run_cases.py --output again.\n{exc}"
        ) from exc


def describe_error(exc: Exception) -> str:
    """The error with what the provider said: OpenRouter wraps it in body["metadata"]["raw"]
    ("Provider returned error" alone does not tell the cause)."""
    text = f"{type(exc).__name__}: {exc}"
    body = getattr(exc, "body", None)
    meta = body.get("metadata") if isinstance(body, dict) else None
    if isinstance(meta, dict) and meta.get("raw"):
        text += f" | {meta.get('provider_name', 'provider')}: {meta['raw']}"
    return text


async def judge_finding(
    structured, record: FindingRecord, output: EvalOutput, chunks: dict[str, str]
) -> JudgedFinding:
    """One judge call. A failed call is recorded, never raised: one finding must not stop all."""
    message = build_judge_message(record, output.cases[record.case_id], chunks)
    judged = JudgedFinding(case_id=record.case_id, run=record.run, check=str(record.check))
    with record_usage() as usage:
        try:
            judged.judge = await structured.ainvoke(
                [SystemMessage(JUDGE_SYSTEM_PROMPT), HumanMessage(message)]
            )
        except Exception as exc:  # one failed judge call must not stop the others
            judged.error = describe_error(exc)
    judged.cost_usd = usage.snapshot("judge", 0).cost_usd
    return judged


def summarize(results: list[JudgedFinding]) -> dict[str, float | int]:
    done = [r.judge for r in results if r.judge is not None]
    n = len(done)

    def pct(count: int) -> float:
        return round(100 * count / n, 1) if n else 0.0

    claims = sum(len(j.unsupported_claims) for j in done)
    costs = [r.cost_usd for r in results if r.cost_usd is not None]
    return {
        "judged": n,
        "judge_errors": len(results) - n,
        "decision_grounded_pct": pct(sum(j.decision_grounded for j in done)),
        "reasoning_grounded_pct": pct(sum(j.reasoning_grounded for j in done)),
        "quotes_relevant_pct": pct(sum(j.quotes_relevant for j in done)),
        "with_unsupported_claims_pct": pct(sum(bool(j.unsupported_claims) for j in done)),
        "unsupported_claims": claims,
        "total_cost_usd": round(sum(costs), 6),
        "calls_without_cost": len(results) - len(costs),
    }


async def judge_all(
    output: EvalOutput, limit: int | None = None, concurrency: int = CONCURRENCY
) -> tuple[list[JudgedFinding], int]:
    """Judge every finding of a finished check; returns the results and the skipped count."""
    records = [r for r in output.findings if r.error is None]
    skipped = len(output.findings) - len(records)
    records = records[:limit]
    cited = [c.chunk_id for r in records for c in r.finding.citations]
    chunks = get_chunk_texts(cited) if cited else {}
    structured = get_judge_llm().with_structured_output(JudgeVerdict, method=STRUCTURED_METHOD)
    gate = asyncio.Semaphore(concurrency)

    async def one(record: FindingRecord) -> JudgedFinding:
        async with gate:
            return await judge_finding(structured, record, output, chunks)

    return list(await asyncio.gather(*(one(r) for r in records))), skipped


def print_report(report: JudgeReport) -> None:
    s = report.summary
    print(f"judge: {report.judge_model} | findings from: {report.source_model} "
          f"({report.retrieval}) | {report.source_file}")
    print(f"judged {s['judged']} findings ({s['judge_errors']} judge errors, "
          f"{report.skipped_stopped_checks} stopped checks skipped)")
    print(f"decision grounded: {s['decision_grounded_pct']}%  "
          f"reasoning grounded: {s['reasoning_grounded_pct']}%  "
          f"quotes relevant: {s['quotes_relevant_pct']}%")
    print(f"with unsupported claims: {s['with_unsupported_claims_pct']}% "
          f"({s['unsupported_claims']} claims)")
    print(f"judge cost: ${s['total_cost_usd']:.4f}"
          + (f" (lower bound: {s['calls_without_cost']} call(s) without cost)"
             if s["calls_without_cost"] else ""))
    for r in report.results:
        if r.error:
            print(f"  ERROR {r.case_id} #{r.run} {r.check}: {r.error}")
        elif r.judge and not (
            r.judge.decision_grounded and r.judge.reasoning_grounded and r.judge.quotes_relevant
        ):
            flags = [name for name, ok in (
                ("decision not grounded", r.judge.decision_grounded),
                ("reasoning not grounded", r.judge.reasoning_grounded),
                ("quotes not relevant", r.judge.quotes_relevant)) if not ok]
            print(f"  {r.case_id} #{r.run} {r.check}: {', '.join(flags)} | {r.judge.reason}")


async def main(path: Path, output: Path | None, limit: int | None) -> None:
    data = load_output(path)
    results, skipped = await judge_all(data, limit)
    report = JudgeReport(
        judge_model=get_settings().judge_model,
        source_file=path.name,
        source_model=data.model,
        retrieval=data.retrieval,
        skipped_stopped_checks=skipped,
        summary=summarize(results),
        results=results,
    )
    print_report(report)
    if output:
        output.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
        print(f"result written to {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", type=Path, help="a file written by run_cases.py --output")
    parser.add_argument("--output", type=Path, help="also write the judgements as JSON")
    parser.add_argument("--limit", type=int, help="judge only the first N findings")
    args = parser.parse_args()
    asyncio.run(main(args.result, args.output, args.limit))
