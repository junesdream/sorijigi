"use client";

import { useTranslations } from "next-intl";
import { useEffect } from "react";

import { CheckNav } from "@/components/check-page/check-nav";
import { TodoChecklist } from "@/components/check-page/todo-checklist";
import { Loading } from "@/components/equalizer";
import { CheckCard } from "@/components/report/check-card";
import { PrintControls } from "@/components/report/print-controls";
import { RunLoadError } from "@/components/run/run-error";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { APP_FULL_NAME } from "@/lib/brand";
import { Link } from "@/i18n/navigation";
import { useLabels } from "@/lib/use-labels";
import { useRunView } from "@/lib/use-run-view";

function Missing({
  runId, title, text, backLabel,
}: { runId: string; title: string; text: string; backLabel: string }) {
  return (
    <Alert className="w-full" data-testid="check-missing">
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription className="flex flex-col items-start gap-2">
        <p>{text}</p>
        <Link href={`/runs/${runId}`} className="underline underline-offset-4">
          {backLabel}
        </Link>
      </AlertDescription>
    </Alert>
  );
}

// One check of a run on its own page: verdict, monetization, to-do checklist, text and sources.
export function CheckScreen({ runId, check }: { runId: string; check: string }) {
  const t = useTranslations("check.screen");
  const disclaimer = useTranslations("common")("disclaimer");
  const reportTitle = useTranslations("shell.pageTitle")("report");
  const labels = useLabels();
  const { view, error, retry } = useRunView(runId);
  const checks = view?.report?.checks ?? [];
  const index = checks.findIndex((result) => result.check === check);
  const result = index >= 0 ? checks[index] : undefined;

  const title = result ? labels.check(result.check) : null;
  useEffect(() => {
    if (title) document.title = `${title} · ${reportTitle} · ${APP_FULL_NAME}`;
  }, [title, reportTitle]);

  if (!view) return error ? <RunLoadError error={error} onRetry={retry} /> : <Loading />;
  if (!view.report) {
    return (
      <Missing
        runId={runId} title={t("noReportTitle")} text={t("noReportBody")} backLabel={t("backToRun")}
      />
    );
  }
  if (!result) {
    return (
      <Missing
        runId={runId} title={t("notFoundTitle")} text={t("notFoundBody")} backLabel={t("backToRun")}
      />
    );
  }

  const nav = (
    <CheckNav
      runId={runId}
      previous={checks[index - 1]?.check ?? null}
      next={checks[index + 1]?.check ?? null}
      position={t("position", { index: index + 1, total: checks.length })}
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
      <p className="text-base font-medium">{disclaimer}</p>
      {nav}
    </div>
  );
}
