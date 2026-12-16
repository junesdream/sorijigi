"use client";

import Link from "next/link";
import { useEffect } from "react";

import { CheckNav } from "@/components/check-page/check-nav";
import { TodoChecklist } from "@/components/check-page/todo-checklist";
import { Loading } from "@/components/equalizer";
import { CheckCard } from "@/components/report/check-card";
import { PrintControls } from "@/components/report/print-controls";
import { RunLoadError } from "@/components/run/run-error";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { APP_FULL_NAME } from "@/lib/brand";
import { checkLabel } from "@/lib/labels";
import { useRunView } from "@/lib/use-run-view";

function Missing({ runId, title, text }: { runId: string; title: string; text: string }) {
  return (
    <Alert className="w-full" data-testid="check-missing">
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription className="flex flex-col items-start gap-2">
        <p>{text}</p>
        <Link href={`/runs/${runId}`} className="underline underline-offset-4">
          Back to the run
        </Link>
      </AlertDescription>
    </Alert>
  );
}

// One check of a run on its own page: verdict, monetization, to-do checklist, text and sources.
export function CheckScreen({ runId, check }: { runId: string; check: string }) {
  const { view, error, retry } = useRunView(runId);
  const checks = view?.report?.checks ?? [];
  const index = checks.findIndex((result) => result.check === check);
  const result = index >= 0 ? checks[index] : undefined;

  const title = result ? checkLabel(result.check) : null;
  useEffect(() => {
    if (title) document.title = `${title} · Report · ${APP_FULL_NAME}`;
  }, [title]);

  if (!view) return error ? <RunLoadError error={error} onRetry={retry} /> : <Loading />;
  if (!view.report) {
    return <Missing runId={runId} title="No report yet" text="This run has no report, so there is no check to show." />;
  }
  if (!result) {
    return <Missing runId={runId} title="Check not found" text="This report has no such check." />;
  }

  const nav = (
    <CheckNav
      runId={runId}
      previous={checks[index - 1]?.check ?? null}
      next={checks[index + 1]?.check ?? null}
      position={`Check ${index + 1} of ${checks.length}`}
    />
  );
  return (
    <div className="flex w-full flex-col gap-4">
      {nav}
      <div className="flex justify-end">
        <PrintControls />
      </div>
      <CheckCard
        result={result}
        todos={
          <TodoChecklist
            runId={runId}
            check={result.check}
            actions={result.obligations ?? []}
            conditions={result.monetization_conditions ?? []}
          />
        }
      />
      <p className="text-base font-medium">{view.report.disclaimer}</p>
      {nav}
    </div>
  );
}
