import { CheckIcon, CircleDashedIcon, Loader2Icon } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatCost, formatDuration } from "@/lib/format";
import { PLATFORM_LABELS, VERDICT_LABELS } from "@/lib/labels";
import { nodeOrder, type RunViewData, type Step, type Steps } from "@/lib/run-steps";

type Platform = keyof typeof PLATFORM_LABELS;

const STATIC_LABELS: Record<string, string> = {
  license_check: "AI tool license",
  build_report: "Build report",
  human_review: "Human review",
};

function stepLabel(node: string): string {
  return STATIC_LABELS[node] ?? PLATFORM_LABELS[node as Platform] ?? node;
}

function verdictVariant(verdict: NonNullable<Step["verdict"]>) {
  if (verdict === "allowed") return "default";
  if (verdict === "not_allowed") return "destructive";
  return verdict === "allowed_with_conditions" ? "secondary" : "outline";
}

function StepIcon({ status, waiting }: { status: Step["status"]; waiting: boolean }) {
  if (status === "running") return <Loader2Icon className="size-4 animate-spin" aria-label="running" />;
  if (status === "done") return <CheckIcon className="size-4 text-green-600" aria-label="done" />;
  return <CircleDashedIcon className={`size-4 ${waiting ? "" : "text-muted-foreground"}`} aria-label="pending" />;
}

function StepRow({ node, step, runStatus }: { node: string; step: Step; runStatus: string }) {
  const waiting = node === "human_review" && runStatus === "review_required";
  // Nothing ran for it, yet the run is past the checks (e.g. skipped: budget limit).
  const skipped = step.status === "pending" && ["review_required", "done"].includes(runStatus)
    && node !== "human_review";
  return (
    <li className="flex items-center gap-3 py-2" data-node={node} data-status={step.status}>
      <StepIcon status={step.status} waiting={waiting} />
      <span className="flex-1 text-sm">{stepLabel(node)}</span>
      {waiting && <Badge variant="outline">Waiting for review</Badge>}
      {skipped && <Badge variant="outline">Not run</Badge>}
      {step.verdict && <Badge variant={verdictVariant(step.verdict)}>{VERDICT_LABELS[step.verdict]}</Badge>}
      {step.durationS != null && (
        <span className="w-32 text-right text-xs text-muted-foreground">
          {formatCost(step.costUsd)} · {formatDuration(step.durationS)}
        </span>
      )}
    </li>
  );
}

export function StepTimeline({
  input, steps, runStatus,
}: {
  input: RunViewData["input"];
  steps: Steps;
  runStatus: string;
}) {
  return (
    <Card className="w-full">
      <CardHeader>
        <CardTitle>Progress</CardTitle>
      </CardHeader>
      <CardContent>
        <ol className="divide-y">
          {nodeOrder(input.target_platforms).map((node) => (
            <StepRow key={node} node={node} step={steps[node] ?? { status: "pending" }} runStatus={runStatus} />
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}
