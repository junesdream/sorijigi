"""Compare a variant's retrieval run with the baseline run and apply the gate.

Run from backend/:
  uv run python evals/compare_retrieval.py <base run dir> <variant run dir> [--write]
Prints per set and mode the paired change (hit@3 and MRR with a bootstrap interval) and the
gate result. --write puts the decision into the variant's manifest.json (the script writes it,
not the developer). A run directory holds retrieval_rows.csv and manifest.json.
"""

import argparse
import csv
import json
from pathlib import Path

from experiment_gate import apply_gate, flips, paired
from stats import paired_bootstrap

from music_rights_agent.schemas.experiment import RunManifest


def read_rows(directory: Path) -> list[dict]:
    with (directory / "retrieval_rows.csv").open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def mrr_change(base: list[dict], variant: list[dict]) -> tuple[float, float, float]:
    a = {(r["set"], r["filter"], r["id"]): float(r["mrr20"]) for r in base}
    diffs = [float(r["mrr20"]) - a[(r["set"], r["filter"], r["id"])]
             for r in variant if (r["set"], r["filter"], r["id"]) in a]
    return paired_bootstrap(diffs)


def of(rows: list[dict], name: str, source_filter: str) -> list[dict]:
    return [r for r in rows if (r["set"], r["filter"]) == (name, source_filter)]


def part(pairs: list, name: str, source_filter: str) -> list:
    return [p for p in pairs if p[0][:2] == (name, source_filter)]


def table(base: list[dict], variant: list[dict]) -> str:
    lines = ["| set | filter | n | file hit@3 | section hit@3 | gains / losses (section) "
             "| MRR@20 change (95 % interval) |", "|---|---|---|---|---|---|---|"]
    file_pairs = paired(base, variant, "file_hit3")
    section_pairs = paired(base, variant, "section_hit3")
    for name, source_filter in sorted({(r["set"], r["filter"]) for r in variant}):
        f = flips(part(file_pairs, name, source_filter))
        s = flips(part(section_pairs, name, source_filter))
        mean, low, high = mrr_change(of(base, name, source_filter),
                                     of(variant, name, source_filter))
        section = f"{s.base_pct:.1f} -> {s.variant_pct:.1f}" if s.n else "-"
        lines.append(f"| {name} | {source_filter} | {f.n} | {f.base_pct:.1f} -> "
                     f"{f.variant_pct:.1f} | {section} | "
                     f"{s.gains} / {s.losses} | {mean:+.3f} ({low:+.3f}, {high:+.3f}) |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("base", type=Path)
    parser.add_argument("variant", type=Path)
    parser.add_argument("--write", action="store_true", help="write the decision to the manifest")
    args = parser.parse_args()
    base, variant = read_rows(args.base), read_rows(args.variant)
    print(table(base, variant))
    result = apply_gate(base, variant)
    print("\n" + "\n".join(f"- {r}" for r in result.decision.reasons))
    print(f"\ngate: {'PASS' if result.decision.passed else 'FAIL'}"
          f" | live app: {'ok' if result.decision.live_app_ok else 'not for the live app'}")
    if args.write:
        path = args.variant / "manifest.json"
        manifest = RunManifest.model_validate(json.loads(path.read_text("utf-8")))
        manifest.baseline_run_id = RunManifest.model_validate(
            json.loads((args.base / "manifest.json").read_text("utf-8"))).run_id
        manifest.decision = result.decision
        path.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
        print(f"decision written to {path}")


if __name__ == "__main__":
    main()
