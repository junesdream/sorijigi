"""Labels that are ambiguous and not scored (docs/evaluation/heldout_review.md).

The label sidecar (`heldout_labels.json`, one entry per check with a `verdict` and a
`monetization` label) marks a label `"scoring": "excluded"` when the developer decided it is
ambiguous. The case file keeps the proposed value; the scoring code skips that one label (not the
whole check) and lists it apart, so it is neither counted for nor against a model.
`run_cases.py --exclusions <sidecar>` and `safety_metrics.py --exclusions <sidecar>` read it;
without the flag nothing is skipped (the dev cases have no ambiguous labels).
"""

import argparse
from collections.abc import Iterable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

Exclusion = tuple[str, str, str]  # (case id, check, kind)
NONE: frozenset[Exclusion] = frozenset()


class _Label(BaseModel):
    model_config = ConfigDict(extra="ignore")
    scoring: Literal["excluded"] | None = None


class _Check(BaseModel):
    model_config = ConfigDict(extra="ignore")
    verdict: _Label = _Label()
    monetization: _Label = _Label()


class LabelSidecar(BaseModel):
    """Only what scoring needs from the sidecar; the reasons and quotes are ignored here."""

    model_config = ConfigDict(extra="ignore")
    cases: dict[str, dict[str, _Check]]


def load_exclusions(path: Path | None) -> frozenset[Exclusion]:
    """Every (case, check, kind) the sidecar marks as excluded; none without a file."""
    if path is None:
        return NONE
    sidecar = LabelSidecar.model_validate_json(path.read_text("utf-8"))
    return frozenset(
        (case_id, check, kind)
        for case_id, checks in sidecar.cases.items() for check, entry in checks.items()
        for kind in ("verdict", "monetization") if getattr(entry, kind).scoring == "excluded"
    )


def add_exclusion_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--exclusions", type=Path, metavar="SIDECAR",
        help="label sidecar (heldout_labels.json): labels it marks excluded are not scored",
    )


def excluded_rows(results: Iterable, exclusions: frozenset[Exclusion]) -> list[dict]:
    """What the model answered for every excluded label (`results`: reporting.CaseResult), listed
    apart from the scored rows: id, run (1-based), check, kind, the proposed label, the answer."""
    rows = []
    for result in sorted(results, key=lambda r: (r.run, r.case.id)):
        for finding in result.findings:
            expected = result.case.expected.get(finding.check)
            if expected is None:
                continue
            for kind, label, actual in (
                ("verdict", expected.verdict.value, finding.verdict.value),
                ("monetization", expected.expected_monetization, finding.monetization),
            ):
                if (result.case.id, str(finding.check), kind) in exclusions:
                    rows.append({"id": result.case.id, "run": result.run + 1,
                                 "check": str(finding.check), "kind": kind,
                                 "proposed_label": label, "actual": actual})
    return rows


def format_excluded(rows: list[dict]) -> str:
    """The listing printed under the summary (ends with a newline); empty when nothing was
    excluded."""
    if not rows:
        return ""
    lines = [f"\nexcluded from scoring (ambiguous labels), {len(rows)} answer(s):"]
    lines += [f"  {r['id']} #{r['run']} | {r['check']} | {r['kind']} | proposed "
              f"{r['proposed_label']} | answered {r['actual']}" for r in rows]
    return "\n".join(lines) + "\n"
