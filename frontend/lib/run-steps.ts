import type { components } from "@/lib/api-types";
import { PLATFORM_ORDER } from "@/lib/labels";
import type { RunEvent } from "@/lib/run-stream";

type S = components["schemas"];
export type RunViewData = S["RunView"];

export type Step = {
  status: "pending" | "running" | "done";
  verdict?: S["Verdict"] | null;
  costUsd?: number | null;
  durationS?: number | null;
  startedAt?: number; // ms timestamp of node_started (live timer); not stored by the backend
};
export type Steps = Record<string, Step>;

// Graph order: license_check, the chosen platforms in backend order, build_report, human_review.
export function nodeOrder(platforms: S["Platform"][]): string[] {
  const chosen = PLATFORM_ORDER.filter((platform) => platforms.includes(platform));
  return ["license_check", ...chosen, "build_report", "human_review"];
}

// What is already known from GET /runs/{id}: finished checks (usage), their verdicts once the
// draft report exists, and the two steps after the checks.
export function stepsFromView(view: RunViewData): Steps {
  const steps: Steps = {};
  const verdicts = new Map<string, S["Verdict"]>();
  const nodeOf = (check: string) => (check === "license" ? "license_check" : check);
  // Finished checks so far (also for a stopped run); the report's verdicts include a human
  // override, so they win once the report exists.
  for (const finding of view.findings ?? []) verdicts.set(nodeOf(finding.check), finding.verdict);
  for (const check of view.report?.checks ?? []) verdicts.set(nodeOf(check.check), check.verdict);
  for (const usage of view.usage ?? []) {
    steps[usage.node] = {
      status: "done",
      verdict: verdicts.get(usage.node),
      costUsd: usage.cost_usd,
      durationS: usage.duration_s,
    };
  }
  if (view.report) steps.build_report = { status: "done" };
  if (view.status === "done") steps.human_review = { status: "done" };
  return steps;
}

export function applyEvent(steps: Steps, event: RunEvent, now: number): Steps {
  if (event.event === "node_started") {
    return { ...steps, [event.data.node]: { status: "running", startedAt: now } };
  }
  if (event.event === "node_finished") {
    const { node, verdict, cost_usd, duration_s } = event.data;
    return { ...steps, [node]: { status: "done", verdict, costUsd: cost_usd, durationS: duration_s } };
  }
  return steps;
}

// Cost of the finished steps so far; incomplete when a step reported no cost.
export function totalCost(steps: Steps): { usd: number; complete: boolean } {
  let usd = 0;
  let complete = true;
  for (const step of Object.values(steps)) {
    if (step.status !== "done" || step.durationS == null) continue; // steps without usage
    if (step.costUsd == null) complete = false;
    else usd += step.costUsd;
  }
  return { usd, complete };
}
