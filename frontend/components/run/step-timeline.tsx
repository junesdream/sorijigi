import { CheckIcon, CircleDashedIcon } from "lucide-react";

import { ElapsedTimer } from "@/components/run/elapsed-timer";
import { Badge } from "@/components/ui/badge";
import { VerdictBadge } from "@/components/verdict-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatCost, formatDuration } from "@/lib/format";
import { PLATFORM_LABELS } from "@/lib/labels";
import { nodeOrder, type RunViewData, type Step, type Steps } from "@/lib/run-steps";
import { Equalizer } from "@/components/equalizer";

type Platform = keyof typeof PLATFORM_LABELS;

const STATIC_LABELS: Record<string, string> = {
  license_check: "AI tool license",
  build_report: "Build report",
  human_review: "Human review",
};

function stepLabel(node: string): string {
  return STATIC_LABELS[node] ?? PLATFORM_LABELS[node as Platform] ?? node;
}

function StepIcon({ status, waiting }: { status: Step["status"]; waiting: boolean }) {
  if (status === "running") return (
      <span role="img" aria-label="running" className="inline-flex">
        <Equalizer size="xs" tone="neon" />
      </span>
    );
  if (status === "done") return <CheckIcon className="size-4 text-neon-green" aria-label="done" />;
  return <CircleDashedIcon className={`size-4 ${waiting ? "" : "text-muted-foreground"}`} aria-label="pending" />;
}

function StepRow({ node, step, runStatus }: { node: string; step: Step; runStatus: string }) {
  const waiting = node === "human_review" && runStatus === "review_required";
  // Nothing ran for it, yet the run is past the checks (e.g. skipped: budget limit).
  const skipped = step.status === "pending" && ["review_required", "done"].includes(runStatus)
    && node !== "human_review";
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2" data-node={node} data-status={step.status}>
      <StepIcon status={step.status} waiting={waiting} />
      <span className="min-w-32 flex-1 text-base">{stepLabel(node)}</span>
      {waiting && <Badge variant="outline">Waiting for review</Badge>}
      {skipped && <Badge variant="outline">Not run</Badge>}
      {step.verdict && <VerdictBadge verdict={step.verdict} />}
      {step.status === "running" && step.startedAt != null && (
        <span className="text-sm text-muted-foreground">
          <ElapsedTimer startedAt={step.startedAt} />
        </span>
      )}
      {step.durationS != null && (
        <span className="text-right text-sm text-muted-foreground sm:w-32">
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
        {/* aria-live: screen readers hear steps start and finish */}
        <ol className="divide-y" aria-live="polite">
          {nodeOrder(input.target_platforms).map((node) => (
            <StepRow key={node} node={node} step={steps[node] ?? { status: "pending" }} runStatus={runStatus} />
          ))}
        </ol>
        {runStatus === "running" && (
          <p className="mt-3 text-base text-muted-foreground">Each check takes about 23–90 s.</p>
        )}
      </CardContent>
    </Card>
  );
}
