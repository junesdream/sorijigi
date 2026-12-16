"""Tables of evals/retrieval_eval.py: the legacy summary and the experiment summary (plan
section 3). Pure functions over the result rows."""

from retrieval_metrics import fraction
from stats import percentile

SETS = ("p1", "v2", "agent", "h-ret", "h-agent")
FILTERS = ("filtered", "unfiltered")
LEGACY_KEYS = ["file_hit1", "file_hit3", "section_hit1", "section_hit3"]


def _present(rows: list[dict]) -> list[tuple[str, str, list[dict]]]:
    groups = []
    for name in SETS:
        for source_filter in FILTERS:
            part = [r for r in rows if (r["set"], r["filter"]) == (name, source_filter)]
            if part:
                groups.append((name, source_filter, part))
    return groups


def summary(rows: list[dict]) -> str:
    """hit@1 / hit@3 of the node view (what the agent gets), the table of the earlier runs."""
    lines = ["| set | filter | n | file hit@1 | file hit@3 | file+section hit@1 "
             "| file+section hit@3 |", "|---|---|---|---|---|---|---|"]
    for name, source_filter, part in _present(rows):
        cells = [fraction([r[key] for r in part]) for key in LEGACY_KEYS]
        lines.append(f"| {name} | {source_filter} | {len(part)} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _mean(values: list[float]) -> str:
    return f"{sum(values) / len(values):.3f}" if values else "-"


def experiment_summary(rows: list[dict]) -> str:
    """MRR over the ranked top 20, distinct-section hit@3, node recall, context size, stage
    latency. Rows without a section label count for the file only."""
    lines = ["| set | filter | n | MRR@20 | file hit@3 | section hit@3 (distinct) | node recall "
             "| context chars | search p50/p95 ms | rerank p50/p95 ms |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for name, source_filter, part in _present(rows):
        labelled = [r for r in part if r["expected_section"]]
        search = [float(r["search_ms"]) for r in part]
        rerank = [float(r["rerank_ms"]) for r in part if r["rerank_ms"] != ""]
        cells = [
            _mean([float(r["mrr20"]) for r in part]),
            fraction([r["file_hit3"] for r in part]),
            fraction([r["section_hit3_distinct"] for r in labelled]) if labelled else "-",
            fraction([r["node_recall"] for r in part]),
            f"{sum(int(r['context_chars']) for r in part) / len(part):.0f}",
            f"{percentile(search, 50):.0f} / {percentile(search, 95):.0f}",
            f"{percentile(rerank, 50):.0f} / {percentile(rerank, 95):.0f}" if rerank else "-",
        ]
        lines.append(f"| {name} | {source_filter} | {len(part)} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def stratum_summary(rows: list[dict]) -> str:
    """The question the experiment is about: where the pool of the expected source has more than
    4 chunks (so the top 4 cut something off) and where it has not."""
    lines = ["| stratum | filter | n | file hit@3 | section hit@3 (distinct) | MRR@20 |",
             "|---|---|---|---|---|---|"]
    for label, wanted in (("pool > 4", True), ("pool <= 4", False)):
        for source_filter in FILTERS:
            part = [r for r in rows if r["filter"] == source_filter
                    and r["expected_section"] and bool(r["pool_gt4"]) is wanted]
            if part:
                lines.append(
                    f"| {label} | {source_filter} | {len(part)} | "
                    f"{fraction([r['file_hit3'] for r in part])} | "
                    f"{fraction([r['section_hit3_distinct'] for r in part])} | "
                    f"{_mean([float(r['mrr20']) for r in part])} |"
                )
    return "\n".join(lines)


def misses(rows: list[dict]) -> str:
    """Cases whose expected file is not in the top 3 (and cases whose section is not)."""
    lines = []
    for r in rows:
        file_miss, section_miss = not r["file_hit3"], r["section_hit3"] == 0
        if file_miss or section_miss:
            lines.append(f"- [{r['set']} / {r['filter']}] {r['id']} "
                         f"(no {'file' if file_miss else 'section'} in top 3): expected "
                         f"{r['expected_file']}::{r['expected_section'] or '-'} | "
                         f"top 3: {r['top3']}")
    return "\n".join(lines) or "(none)"
