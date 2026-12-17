"use client";

import { CheckIcon, CircleDashedIcon } from "lucide-react";
import { useTranslations } from "next-intl";

import { ElapsedTimer } from "@/components/run/elapsed-timer";
import { Badge } from "@/components/ui/badge";
import { VerdictBadge } from "@/components/verdict-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatCost, formatDuration } from "@/lib/format";
import { nodeOrder, type RunViewData, type Step, type Steps } from "@/lib/run-steps";
import { useLabels } from "@/lib/use-labels";
import { Equalizer } from "@/components/equalizer";

type Translate = ReturnType<typeof useTranslations>;

function StepIcon({
  status, waiting, t,
}: { status: Step["status"]; waiting: boolean; t: Translate }) {
  if (status === "running") return (
      <span role="img" aria-label={t("iconRunning")} className="inline-flex">
        <Equalizer size="xs" tone="neon" />
      </span>
    );
  if (status === "done") {
    return <CheckIcon className="size-4 text-neon-green" aria-label={t("iconDone")} />;
  }
  return (
    <CircleDashedIcon
      className={`size-4 ${waiting ? "" : "text-muted-foreground"}`}
      aria-label={t("iconPending")}
    />
  );
}

function StepRow({
  node, step, runStatus, label, t,
}: { node: string; step: Step; runStatus: string; label: string; t: Translate }) {
  const waiting = node === "human_review" && runStatus === "review_required";
  // Nothing ran for it, yet the run is past the checks (e.g. skipped: budget limit).
  const skipped = step.status === "pending" && ["review_required", "done"].includes(runStatus)
    && node !== "human_review";
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2" data-node={node} data-status={step.status}>
      <StepIcon status={step.status} waiting={waiting} t={t} />
      <span className="min-w-32 flex-1 text-base">{label}</span>
      {waiting && <Badge variant="outline">{t("waitingForReview")}</Badge>}
      {skipped && <Badge variant="outline">{t("notRun")}</Badge>}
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
  const t = useTranslations("run.timeline");
  const labels = useLabels();
  // A node is the license check, the report build, the human review or one platform.
  const stepLabel = (node: string) => {
    if (node === "license_check") return labels.check("license");
    if (node === "build_report") return t("buildReport");
    if (node === "human_review") return t("humanReview");
    return labels.platform(node as Parameters<typeof labels.platform>[0]);
  };
  return (
    <Card className="w-full">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
      </CardHeader>
      <CardContent>
        {/* aria-live: screen readers hear steps start and finish */}
        <ol className="divide-y" aria-live="polite">
          {nodeOrder(input.target_platforms).map((node) => (
            <StepRow
              key={node} node={node} step={steps[node] ?? { status: "pending" }}
              runStatus={runStatus} label={stepLabel(node)} t={t}
            />
          ))}
        </ol>
        {runStatus === "running" && (
          <p className="mt-3 text-base text-muted-foreground">{t("duration")}</p>
        )}
      </CardContent>
    </Card>
  );
}
