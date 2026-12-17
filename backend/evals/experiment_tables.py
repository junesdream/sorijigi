"""The tables of docs/evaluation/retrieval_experiment_results.md, from the run directories of the
retrieval stage (baseline and variants side by side). No index build, no model, no API call.

Run from backend/:
  uv run python evals/experiment_tables.py evals/results/exp [--chroma data/chroma]
A run directory is `<exp dir>/ret-<variant>/` with retrieval_rows.csv, traces.json, manifest.json.
`--chroma` adds the text-level hit (touched_hits.py), which reads the chunk metadata.
"""

import argparse
import csv
import json
from pathlib import Path

from experiment_gate import flips, paired
from retrieval_cases import load_cases
from stats import percentile
from touched_hits import label_hit, text_hit

VARIANTS = ("base", "rerank", "rewrite", "chunk-overlap", "chunk-heading", "chunk-semantic")
FILTERS = ("filtered", "unfiltered")
DEV = ("p1", "v2", "agent")


def read_run(directory: Path) -> dict:
    with (directory / "retrieval_rows.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    manifest = json.loads((directory / "manifest.json").read_text("utf-8"))
    return {"rows": rows, "manifest": manifest, "directory": directory}


def part(rows: list[dict], sets: tuple[str, ...], mode: str, column: str | None = None) -> list:
    """Rows of the sets and mode; with `column` the scored values (rows with no value skipped)."""
    chosen = [r for r in rows if r["set"] in sets and r["filter"] == mode]
    if column is None:
        return chosen
    return [r[column] for r in chosen if r[column] not in ("", None)]


def count(values: list[str]) -> str:
    hits = sum(1 for v in values if v in ("1", "True"))
    return f"{hits}/{len(values)} ({100 * hits / len(values):.0f} %)" if values else "-"


def mean(values: list[str]) -> str:
    return f"{sum(map(float, values)) / len(values):.3f}" if values else "-"


def quality_table(runs: dict, sets: tuple[str, ...], title: str) -> str:
    lines = [f"**{title}**", "",
             "| variant | mode | n | file hit@1 | file hit@3 | section hit@1 | section hit@3 "
             "| MRR@20 | node recall | context chars |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for variant, run in runs.items():
        for mode in FILTERS:
            rows = part(run["rows"], sets, mode)
            if not rows:
                continue
            labelled = [r for r in rows if r["expected_section"]]
            chars = sum(int(r["context_chars"]) for r in rows) / len(rows)
            lines.append(
                f"| {variant} | {mode} | {len(rows)} | {count(part(rows, sets, mode, 'file_hit1'))}"
                f" | {count(part(rows, sets, mode, 'file_hit3'))}"
                f" | {count(part(labelled, sets, mode, 'section_hit1'))}"
                f" | {count(part(labelled, sets, mode, 'section_hit3'))}"
                f" | {mean(part(rows, sets, mode, 'mrr20'))}"
                f" | {count(part(rows, sets, mode, 'node_recall'))} | {chars:.0f} |")
    return "\n".join(lines)


def stratum_table(runs: dict) -> str:
    lines = ["**H-ret, filtered, by pool size** (pool > 4: the source has more than 4 chunks, so "
             "the node's top 4 cut something off)", "",
             "| variant | pool | n | file hit@3 | section hit@3 | MRR@20 |",
             "|---|---|---|---|---|---|"]
    for variant, run in runs.items():
        for label, wanted in (("> 4", "True"), ("<= 4", "False")):
            rows = [r for r in part(run["rows"], ("h-ret",), "filtered") if r["pool_gt4"] == wanted]
            lines.append(f"| {variant} | {label} | {len(rows)} | "
                         f"{count(part(rows, ('h-ret',), 'filtered', 'file_hit3'))} | "
                         f"{count(part(rows, ('h-ret',), 'filtered', 'section_hit3'))} | "
                         f"{mean(part(rows, ('h-ret',), 'filtered', 'mrr20'))} |")
    return "\n".join(lines)


def stage_ms(rows: list[dict], column: str) -> str:
    values = [float(r[column]) for r in rows if r[column] != ""]
    return f"{percentile(values, 50):.0f} / {percentile(values, 95):.0f}" if values else "-"


def cost_table(runs: dict) -> str:
    lines = ["| variant | wall s | search p50/p95 ms | rewrite p50/p95 ms | rerank p50/p95 ms "
             "| OpenRouter $ | chunks (median chars) | peak RSS MB |",
             "|---|---|---|---|---|---|---|---|"]
    for variant, run in runs.items():
        m, rows = run["manifest"], run["rows"]
        stats = m["index"]["chunk_stats"]
        lines.append(
            f"| {variant} | {m['timing']['wall_seconds']:.0f} | {stage_ms(rows, 'search_ms')} | "
            f"{stage_ms(rows, 'rewrite_ms')} | {stage_ms(rows, 'rerank_ms')} | "
            f"{m['cost']['total_usd']:.4f} | {stats['count']} ({stats['chars_median']:.0f}) | "
            f"{m['cost']['peak_rss_mb']:.0f} |")
    return "\n".join(lines)


def flip_lists(runs: dict) -> str:
    """The questions that changed on the primary metric (H-ret, filtered, section hit@3)."""
    base = runs["base"]["rows"]
    lines = []
    for variant, run in runs.items():
        if variant == "base":
            continue
        pairs = [p for p in paired(base, run["rows"], "section_hit3")
                 if p[0][0] == "h-ret" and p[0][1] == "filtered"]
        gains = sorted(k[2] for k, a, b in pairs if b and not a)
        losses = sorted(k[2] for k, a, b in pairs if a and not b)
        lines.append(f"- **{variant}** ({len(gains)} gains, {len(losses)} losses): "
                     f"gains {', '.join(gains) or '-'}; losses {', '.join(losses) or '-'}")
    return "\n".join(lines)


def decision_table(runs: dict) -> str:
    lines = ["| variant | primary: section hit@3 on H-ret, filtered | gate | for the live app |",
             "|---|---|---|---|"]
    for variant, run in runs.items():
        decision = run["manifest"].get("decision")
        if variant == "base" or not decision:
            continue
        f = flips([p for p in paired(runs["base"]["rows"], run["rows"], "section_hit3")
                   if p[0][0] == "h-ret" and p[0][1] == "filtered"])
        lines.append(f"| {variant} | {f.base_pct:.1f} -> {f.variant_pct:.1f} "
                     f"({f.delta_points:+.1f}; {f.gains} gains / {f.losses} losses) | "
                     f"{'pass' if decision['passed'] else 'FAIL'} | "
                     f"{'yes' if decision['live_app_ok'] else 'no'} |")
    return "\n".join(lines)


def text_level_table(runs: dict, chroma_dir: Path, policies_dir: Path) -> str:
    """Label-based and text-level hit@3 of the node view on every set, per variant and mode."""
    import chromadb

    client = chromadb.PersistentClient(path=str(chroma_dir))
    cases = {(c.set, c.id): c for c in load_cases(policies_dir, (*DEV, "h-ret"))}
    lines = ["| variant | mode | n | label hit@3 | text hit@3 | extra hits from merged text |",
             "|---|---|---|---|---|---|"]
    for variant, run in runs.items():
        traces = json.loads((run["directory"] / "traces.json").read_text("utf-8"))
        metadata = client.get_collection(run["manifest"]["index"]["collection"]).get(
            include=["metadatas"])
        by_id = dict(zip(metadata["ids"], metadata["metadatas"], strict=True))
        for mode in FILTERS:
            labels = texts = n = 0
            for row, trace in zip(run["rows"], traces, strict=True):
                case = cases[(row["set"], row["id"])]
                if row["filter"] != mode or not case.expected_sections:
                    continue
                assert trace["query"] == row["question"], "rows and traces are out of step"
                top = [by_id[h["chunk_id"]] for h in trace["hits"][:3]]
                wanted = set(case.expected_sections)
                n += 1
                labels += label_hit(top, case.expected_file, wanted)
                texts += text_hit(top, case.expected_file, wanted)
            lines.append(f"| {variant} | {mode} | {n} | {labels} ({100 * labels / n:.0f} %) | "
                         f"{texts} ({100 * texts / n:.0f} %) | {texts - labels} |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("exp_dir", type=Path)
    parser.add_argument("--chroma", type=Path, help="Chroma directory: adds the text-level table")
    parser.add_argument("--policies", type=Path, default=Path("data/policies"))
    args = parser.parse_args()
    runs = {v: read_run(args.exp_dir / f"ret-{v}") for v in VARIANTS
            if (args.exp_dir / f"ret-{v}").exists()}
    sections = [decision_table(runs), quality_table(runs, ("h-ret",), "H-ret (51 questions)"),
                quality_table(runs, DEV, "Development sets (p1 + v2 + agent, 40 questions)"),
                stratum_table(runs), cost_table(runs), flip_lists(runs)]
    if args.chroma:
        sections.append(text_level_table(runs, args.chroma, args.policies))
    print("\n\n".join(sections))


if __name__ == "__main__":
    main()
