"use client";

import Link from "next/link";

import { InputSummary } from "@/components/run/input-summary";
import { ReportView } from "@/components/report/report-view";
import { ReviewForm } from "@/components/review/review-form";
import { RunLoadError } from "@/components/run/run-error";
import { RunBanner } from "@/components/run/run-banner";
import { RunControls } from "@/components/run/run-controls";
import { StepTimeline } from "@/components/run/step-timeline";
import { Badge } from "@/components/ui/badge";
import { runStatusBadge } from "@/lib/labels";
import { totalCost } from "@/lib/run-steps";
import { useRun } from "@/lib/use-run";

export function RunScreen({ runId }: { runId: string }) {
  const { view, steps, streaming, error, stop, resume, reload, retry } = useRun(runId);

  if (!view) {
    return error ? (
      <RunLoadError error={error} onRetry={retry} />
    ) : (
      <p className="text-sm text-muted-foreground">Loading…</p>
    );
  }

  const status = streaming ? "running" : view.status;
  // Resume after a stop, a failed run, or a stream that broke before the run could continue.
  const badge = runStatusBadge(status, view.report?.status);
  const canResume = !streaming && ["interrupted", "error", "running", "created"].includes(view.status);

  return (
    <div className="flex w-full flex-col items-center gap-6">
      <div className="flex w-full items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <span className="font-mono text-xs text-muted-foreground">Run {runId}</span>
          <Badge variant={badge.variant} data-testid="run-status">{badge.label}</Badge>
        </div>
        <Link href="/" className="text-sm underline underline-offset-4">
          New check
        </Link>
      </div>
      <InputSummary input={view.input} />
      <StepTimeline input={view.input} steps={steps} runStatus={status} />
      <RunControls
        streaming={streaming}
        canResume={canResume}
        cost={totalCost(steps)}
        onStop={stop}
        onResume={resume}
      />
      <RunBanner status={status} streaming={streaming} error={error} onReload={reload} />
      {view.report && <ReportView report={view.report} />}
      {status === "review_required" && view.report && (
        <ReviewForm
          runId={runId}
          report={view.report}
          reviewError={view.review_error}
          onSubmitted={reload}
        />
      )}
    </div>
  );
}
