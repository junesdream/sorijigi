"""Result container, verbose output and summaries for evals/run_cases.py."""

import ast
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from music_rights_agent.schemas.eval import EvalCase, FindingRecord
from music_rights_agent.schemas.report import Finding
from music_rights_agent.schemas.retrieval import SearchTrace
from music_rights_agent.schemas.usage import NodeUsage


@dataclass
class SearchCall:
    """One search_policy call of a check: the query the agent wrote and the chunks it got."""

    query: str
    chunks: list[str] = field(default_factory=list)  # "file::section (relevance)", best first


def query_of(input_str: str, inputs: dict | None = None) -> str:
    """The query text of a search_policy tool call (LangChain passes it as a dict repr)."""
    if inputs and isinstance(inputs.get("query"), str):
        return inputs["query"]
    try:
        parsed = ast.literal_eval(input_str)
    except (ValueError, SyntaxError):
        return input_str
    return parsed["query"] if isinstance(parsed, dict) and "query" in parsed else input_str


def parse_chunks(tool_output: str) -> list[str]:
    """'file::section (relevance)' of every chunk in the text the search tool returned."""
    chunks = []
    for block in tool_output.split("\n\n---\n\n"):
        header = block.split("\ntext:", 1)[0]  # the chunk text itself may contain "file: ..."
        fields = dict(ln.split(": ", 1) for ln in header.splitlines() if ": " in ln)
        if "file" in fields:
            chunks.append(
                f"{fields['file']}::{fields.get('section', '?')} ({fields.get('relevance', '?')})"
            )
    return chunks


@dataclass
class CaseResult:
    case: EvalCase
    seconds: float
    findings: list[Finding] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    run: int = 0  # index of the repetition (--runs)
    usage: list[NodeUsage] = field(default_factory=list)  # per node, as reported by OpenRouter
    # check name -> its search_policy calls, in order (only filled with --verbose)
    searches: dict[str, list[SearchCall]] = field(default_factory=dict)
    traces: list[SearchTrace] = field(default_factory=list)  # every search, always captured


def _cost(cost: float | None) -> str:
    return f"${cost:.4f}" if cost is not None else "n/a"


def format_verbose(result: CaseResult) -> str:
    lines = []
    for f in result.findings:
        lines += [
            f"  [{f.check}] verdict={f.verdict.value} monetization={f.monetization}",
            f"    monetization_note: {f.monetization_note}",
            *([f"    model said verdict: {f.original_verdict.value}"]
              if f.original_verdict else []),
            *[f"    monetization_condition: {c}" for c in f.monetization_conditions],
            *([f"    model said monetization: {f.original_monetization}"]
              if f.original_monetization else []),
            f"    reasoning: {f.reasoning[:300]}",
        ]
        lines += [f"    quote [{c.file}]: \"{c.quote}\"" for c in f.citations]
        calls = result.searches.get(str(f.check), [])
        lines.append(f"    searches: {len(calls) or '(none)'}")
        for n, call in enumerate(calls, 1):
            lines.append(f"      q{n}: {call.query}")
            lines += [f"        - {chunk}" for chunk in call.chunks or ["(no result)"]]
        node = "license_check" if f.check == "license" else str(f.check)
        for u in (u for u in result.usage if u.node == node):
            lines.append(
                f"    usage: {u.tokens_in} in / {u.tokens_out} out, "
                f"cost {_cost(u.cost_usd)}, {u.duration_s:.1f}s"
            )
    return "\n".join(lines)


def cost_line(results: list[CaseResult]) -> str:
    """Total cost as the provider reported it (OpenRouter does, the Anthropic API does not).

    Nodes without a cost are counted, never guessed."""
    usage = [u for r in results for u in r.usage]
    priced = [u.cost_usd for u in usage if u.cost_usd is not None]
    if usage and not priced:
        return "total cost: n/a (the provider reported no cost; not estimated)"
    missing = len(usage) - len(priced)
    note = f" (lower bound: {missing} node(s) without reported cost)" if missing else ""
    return f"total cost: ${sum(priced):.4f}{note}"


def token_line(results: list[CaseResult]) -> str:
    """Total tokens of all nodes, as reported by the provider (known for every provider)."""
    usage = [u for r in results for u in r.usage]
    tokens_in, tokens_out = sum(u.tokens_in for u in usage), sum(u.tokens_out for u in usage)
    return f"total tokens: {tokens_in} in / {tokens_out} out"


def _accuracy_line(name: str, matches: list[bool], note: str = "") -> str:
    hits = sum(matches)
    accuracy = hits / len(matches) if matches else 0.0
    return f"{name}: {hits}/{len(matches)} = {accuracy:.0%}{note}"


def score_rows(
    results: list[CaseResult], confirmed_only: bool
) -> tuple[list[tuple[str, ...]], list[tuple[str, ...]], int]:
    """Verdict rows, monetization rows (id, check, expected, actual, match) and errored cases."""
    rows: list[tuple[str, str, str, str, str]] = []
    money_rows: list[tuple[str, str, str, str, str]] = []
    errored = 0
    for result in sorted(results, key=lambda r: r.case.id):
        if not result.findings:
            errored += 1
            rows.append((result.case.id, "-", "-", "error", "ERROR"))
            continue
        for finding in result.findings:
            expected = result.case.expected.get(finding.check)
            if expected is None:
                continue
            wanted, actual = expected.verdict.value, finding.verdict.value
            rows.append((result.case.id, str(finding.check), wanted, actual,
                         "yes" if wanted == actual else "NO"))
            label = expected.expected_monetization
            status = expected.monetization_label_status
            if label is None or (confirmed_only and status != "confirmed"):
                continue
            money_rows.append((result.case.id, str(finding.check), f"{label} ({status})",
                               finding.monetization,
                               "yes" if label == finding.monetization else "NO"))
    return rows, money_rows, errored


def print_summary(
    results: list[CaseResult],
    total_seconds: float,
    confirmed_only: bool,
    model: str,
    retrieval: str,
) -> None:
    print(f"\nmodel: {model} | retrieval: {retrieval}")
    rows, money_rows, errored = score_rows(results, confirmed_only)
    print("\nid | check | expected | actual | match")
    for row in rows:
        print(" | ".join(row))

    print("\nid | check | expected_monetization | actual | match")
    for row in money_rows:
        print(" | ".join(row))

    compared = [row[4] == "yes" for row in rows if row[4] != "ERROR"]
    errored_note = f" (excludes {errored} errored case(s))" if errored else ""
    print("\n" + _accuracy_line("accuracy", compared, errored_note))
    scope = " (confirmed labels only)" if confirmed_only else " (draft + confirmed labels)"
    print(_accuracy_line("monetization_accuracy", [r[4] == "yes" for r in money_rows], scope))
    print(cost_line(results))
    print(token_line(results))
    print(f"total time: {total_seconds:.1f}s")


_ROW_KEYS = ("id", "check", "expected", "actual", "match")


def _percent(rows: list[tuple[str, ...]]) -> float:
    scored = [row[4] == "yes" for row in rows if row[4] != "ERROR"]
    return 100 * sum(scored) / len(scored) if scored else 0.0


def _range_line(name: str, values: list[float]) -> str:
    mean = sum(values) / len(values)
    return f"{name}: mean {mean:.0f}%  min {min(values):.0f}%  max {max(values):.0f}%"


def print_multi_summary(
    results: list[CaseResult],
    runs: int,
    total_seconds: float,
    confirmed_only: bool,
    model: str,
    retrieval: str,
) -> None:
    print(f"\nmodel: {model} | retrieval: {retrieval}")
    verdict_pct, money_pct = [], []
    for i in range(runs):
        rows, money_rows, _ = score_rows([r for r in results if r.run == i], confirmed_only)
        verdict_pct.append(_percent(rows))
        money_pct.append(_percent(money_rows))
    print(f"\nOver {runs} runs (per-run values: verdict "
          f"{', '.join(f'{v:.0f}%' for v in verdict_pct)}; monetization "
          f"{', '.join(f'{v:.0f}%' for v in money_pct)})")
    print(_range_line("verdict accuracy", verdict_pct))
    print(_range_line("monetization accuracy", money_pct))

    answers: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for result in results:
        for f in result.findings:
            answers[(result.case.id, str(f.check), "verdict")].append(f.verdict.value)
            answers[(result.case.id, str(f.check), "monetization")].append(f.monetization)

    def agreement(values: list[str]) -> float:  # share of runs that gave the majority answer
        return Counter(values).most_common(1)[0][1] / len(values)

    print("\nid | check | verdict agreement | monetization agreement")
    unstable = []
    for case_id, check in sorted({(k[0], k[1]) for k in answers}):
        v, m = answers[(case_id, check, "verdict")], answers[(case_id, check, "monetization")]
        print(f"{case_id} | {check} | {agreement(v):.0%} | {agreement(m):.0%}")
        for metric, values in (("verdict", v), ("monetization", m)):
            if agreement(values) < 1:
                counts = ", ".join(f"{a}×{n}" for a, n in Counter(values).most_common())
                unstable.append(f"{case_id} | {check} | {metric} | {counts}")
    print(f"\nUnstable checks (agreement < 100%): {len(unstable)}")
    for line in unstable:
        print(f"  {line}")
    print(cost_line(results))
    print(token_line(results))
    print(f"total time: {total_seconds:.1f}s")


def finding_records(results: list[CaseResult]) -> list[dict]:
    """The full finding of every check (verdict, notes, quotes, required actions), for the judge."""
    records = []
    for result in sorted(results, key=lambda r: (r.run, r.case.id)):
        for finding in result.findings:
            prefix = f"{finding.check}: "
            errors = [e.removeprefix(prefix) for e in result.errors if e.startswith(prefix)]
            error = errors[0] if errors else None
            records.append(
                FindingRecord(
                    case_id=result.case.id, run=result.run + 1, check=finding.check,
                    finding=finding, error=error,
                ).model_dump(mode="json")
            )
    return records


def write_json(
    path: Path,
    results: list[CaseResult],
    *,
    model: str,
    retrieval: str,
    runs: int,
    total_seconds: float,
    confirmed_only: bool,
) -> None:
    """Machine-readable result of one eval invocation; the model name is part of it."""
    costs = [u.cost_usd for r in results for u in r.usage if u.cost_usd is not None]
    per_run = []
    for i in range(runs):
        rows, money_rows, errored = score_rows([r for r in results if r.run == i], confirmed_only)
        per_run.append(
            {
                "run": i + 1,
                "verdict_accuracy_pct": _percent(rows),
                "monetization_accuracy_pct": _percent(money_rows),
                "errored_cases": errored,
                "verdict_rows": [dict(zip(_ROW_KEYS, row, strict=True)) for row in rows],
                "monetization_rows": [dict(zip(_ROW_KEYS, row, strict=True)) for row in money_rows],
                "errors": {r.case.id: r.errors for r in results if r.run == i and r.errors},
            }
        )
    payload = {
        "model": model,
        "retrieval": retrieval,
        "runs": runs,
        "confirmed_only": confirmed_only,
        "total_seconds": round(total_seconds, 1),
        "total_cost_usd": round(sum(costs), 6),
        "total_tokens_in": sum(u.tokens_in for r in results for u in r.usage),
        "total_tokens_out": sum(u.tokens_out for r in results for u in r.usage),
        "nodes_without_cost": sum(1 for r in results for u in r.usage if u.cost_usd is None),
        "per_run": per_run,
        # Read by evals/judge.py: the case inputs once, every finding with its full text.
        "cases": {r.case.id: r.case.input.model_dump(mode="json") for r in results},
        "findings": finding_records(results),
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
