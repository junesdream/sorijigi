import type { components } from "@/lib/api-types";
import type { Labels } from "@/lib/use-labels";

type S = components["schemas"];

// One row per check for the report charts: counts come from the report, time and cost from the
// run's usage (GET /runs/{id}). A check that has no usage row (or no cost) has null there.
export type CheckMetrics = {
  check: S["CheckResult"]["check"];
  name: string;
  shortName: string;
  actions: number; // required actions
  conditions: number; // conditions for earning money
  seconds: number | null;
  costUsd: number | null;
};

const nodeOf = (check: S["CheckResult"]["check"]) => (check === "license" ? "license_check" : check);

export function checkMetrics(
  report: S["Report"], usage: S["NodeUsage"][], labels: Labels,
): CheckMetrics[] {
  const byNode = new Map(usage.map((row) => [row.node, row]));
  return (report.checks ?? []).map((result) => {
    const row = byNode.get(nodeOf(result.check));
    return {
      check: result.check,
      name: labels.check(result.check),
      shortName: labels.checkShort(result.check),
      actions: result.obligations?.length ?? 0,
      conditions: result.monetization_conditions?.length ?? 0,
      seconds: row ? row.duration_s : null,
      costUsd: row ? row.cost_usd : null,
    };
  });
}
