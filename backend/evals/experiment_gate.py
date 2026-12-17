"""The gate to the end-to-end stage (plan section 3), applied to two retrieval runs.

Rows are paired by (set, filter, id). The thresholds are fixed here, before the first run:
  primary   file+section hit@3, filtered mode, on H-ret: gain >= PRIMARY_GAIN_POINTS and the
            exact one-sided sign test on the questions that flipped (alpha 0.05)
  no loss   file hit@3 on any set and mode: loss <= MAX_LOSS_POINTS
  latency   p95 of the search time (rewrite + search + rerank) at most MAX_ADDED_P95_MS above
            the baseline. Over the budget the variant is still run, but marked not for the live
            app (`live_app_ok` false); it does not block the gate.
A variant that was not measured on H-ret does not pass (the primary metric is missing).
"""

from dataclasses import dataclass, field

from stats import passes_sign_test, percentile, sign_test_p

from music_rights_agent.schemas.experiment import DecisionInfo

PRIMARY_SET = "h-ret"
PRIMARY_GAIN_POINTS = 8.0
MAX_LOSS_POINTS = 3.0
MAX_ADDED_P95_MS = 1000.0
ALPHA = 0.05
THRESHOLDS = {
    "primary_gain_points": PRIMARY_GAIN_POINTS, "sign_test_alpha": ALPHA,
    "max_file_hit3_loss_points": MAX_LOSS_POINTS, "max_added_p95_ms": MAX_ADDED_P95_MS,
}

Key = tuple[str, str, str]


def truthy(value: object) -> bool:
    return str(value) in ("True", "true", "1")


def paired(base: list[dict], variant: list[dict], column: str) -> list[tuple[Key, bool, bool]]:
    """(key, base hit, variant hit) for every row of both runs with a value in `column`."""
    def table(rows: list[dict]) -> dict[Key, bool]:
        return {(r["set"], r["filter"], r["id"]): truthy(r[column])
                for r in rows if r.get(column) not in ("", None)}

    a, b = table(base), table(variant)
    return [(key, a[key], b[key]) for key in a if key in b]


@dataclass
class Flips:
    n: int
    gains: int
    losses: int
    base_pct: float
    variant_pct: float

    @property
    def delta_points(self) -> float:
        return self.variant_pct - self.base_pct


def flips(pairs: list[tuple[Key, bool, bool]]) -> Flips:
    n = len(pairs)
    gains = sum(1 for _, a, b in pairs if b and not a)
    losses = sum(1 for _, a, b in pairs if a and not b)
    base_hits = sum(1 for _, a, _ in pairs if a)
    variant_hits = sum(1 for _, _, b in pairs if b)
    return Flips(n, gains, losses, 100 * base_hits / n if n else 0.0,
                 100 * variant_hits / n if n else 0.0)


def search_ms(rows: list[dict]) -> list[float]:
    def ms(row: dict, key: str) -> float:
        return float(row[key]) if row.get(key) not in ("", None) else 0.0

    return [ms(r, "rewrite_ms") + ms(r, "search_ms") + ms(r, "rerank_ms") for r in rows]


@dataclass
class GateResult:
    decision: DecisionInfo
    primary: Flips | None
    losses: dict[str, Flips] = field(default_factory=dict)
    added_p95_ms: float = 0.0


def apply_gate(base: list[dict], variant: list[dict]) -> GateResult:
    reasons: list[str] = []
    primary_rows = [(k, a, b) for k, a, b in paired(base, variant, "section_hit3")
                    if k[0] == PRIMARY_SET and k[1] == "filtered"]
    primary = flips(primary_rows) if primary_rows else None
    ok = True
    if primary is None:
        ok = False
        reasons.append(f"no {PRIMARY_SET} rows in both runs: the primary metric is missing")
    else:
        enough = primary.delta_points >= PRIMARY_GAIN_POINTS
        significant = passes_sign_test(primary.gains, primary.losses, ALPHA)
        p = sign_test_p(primary.gains, primary.losses)
        reasons.append(f"primary {PRIMARY_SET} file+section hit@3: {primary.base_pct:.1f} -> "
                       f"{primary.variant_pct:.1f} ({primary.delta_points:+.1f} points; "
                       f"{primary.gains} gains, {primary.losses} losses, sign test p={p:.3f})")
        if not (enough and significant):
            ok = False
            reasons.append(f"primary fails: needs >= +{PRIMARY_GAIN_POINTS:g} points and p <= "
                           f"{ALPHA}")
    losses: dict[str, Flips] = {}
    file_pairs = paired(base, variant, "file_hit3")
    for key in sorted({(k[0], k[1]) for k, _, _ in file_pairs}):
        part = flips([p for p in file_pairs if (p[0][0], p[0][1]) == key])
        losses[f"{key[0]}/{key[1]}"] = part
        if -part.delta_points > MAX_LOSS_POINTS:
            ok = False
            reasons.append(f"file hit@3 on {key[0]}/{key[1]} lost {-part.delta_points:.1f} "
                           f"points (limit {MAX_LOSS_POINTS:g})")
    added = percentile(search_ms(variant), 95) - percentile(search_ms(base), 95)
    live = added <= MAX_ADDED_P95_MS
    reasons.append(f"added p95 latency per search: {added:+.0f} ms (budget "
                   f"{MAX_ADDED_P95_MS:g} ms)" + ("" if live else ": not for the live app"))
    decision = DecisionInfo(thresholds=THRESHOLDS, passed=ok, live_app_ok=live, reasons=reasons)
    return GateResult(decision, primary, losses, added)
