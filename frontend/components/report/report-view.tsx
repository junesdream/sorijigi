"use client";

import { useTranslations } from "next-intl";

import { PrintControls } from "@/components/report/print-controls";
import { CheckCard } from "@/components/report/check-card";
import { TodoChart } from "@/components/report/charts/todo-chart";
import { UsageCharts } from "@/components/report/charts/usage-charts";
import { LicenseBanner } from "@/components/report/license-banner";
import { ResultGlance } from "@/components/report/result-glance";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { components } from "@/lib/api-types";
import { checkMetrics } from "@/lib/check-metrics";
import { blockingLicense } from "@/lib/license-block";
import { useLabels } from "@/lib/use-labels";

type Report = components["schemas"]["Report"];
type NodeUsage = components["schemas"]["NodeUsage"];

function formatReviewedAt(value: string): string {
  return `${value.slice(0, 16).replace("T", " ")} UTC`;
}

// Read-only report (summary, charts, links to the check pages), used for the draft (while the
// review is pending) and the final report.
// `withAudio`: the run has audio results (shown next to the report); the verdicts never use them.
export function ReportView({
  runId, report, usage = [], withAudio = false,
}: {
  runId: string;
  report: Report;
  usage?: NodeUsage[];
  withAudio?: boolean;
}) {
  const t = useTranslations("report.view");
  const disclaimer = useTranslations("common")("disclaimer");
  const labels = useLabels();
  const final = report.status !== "draft";
  const checks = report.checks ?? [];
  const metrics = checkMetrics(report, usage, labels);
  const blocked = blockingLicense(checks) !== null;
  const snapshots = Object.entries(report.policy_as_of ?? {});
  return (
    <Card className="w-full" data-testid="report">
      <CardHeader className="flex-row flex-wrap items-center gap-3">
        <CardTitle className="flex-1">{final ? t("finalReport") : t("draftReport")}</CardTitle>
        <Badge variant="secondary">{labels.reportStatus(report.status)}</Badge>
        {final && <PrintControls />}
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <p className="hidden text-base print:block">
          {report.track.title} — {report.track.artist}
        </p>
        <p className="text-base text-muted-foreground" data-testid="report-basis">
          {t(withAudio ? "basisWithAudio" : "basis")}
        </p>
        {final && (
          <Alert
            variant={report.status === "rejected" ? "destructive" : "default"}
            data-testid="reviewed-note"
          >
            <AlertDescription>
              <p className="font-medium">
                {report.status === "rejected" ? t("rejectedByReviewer") : t("reviewedByHuman")}
              </p>
              {report.reviewed_at && <p>{t("reviewedAt", { time: formatReviewedAt(report.reviewed_at) })}</p>}
              {report.reviewer_comment && (
                <p>
                  {t(report.status === "rejected" ? "reasonLine" : "commentLine", {
                    text: report.reviewer_comment,
                  })}
                </p>
              )}
            </AlertDescription>
          </Alert>
        )}
        {(report.errors ?? []).length > 0 && (
          <Alert variant="destructive">
            <AlertDescription>
              {(report.errors ?? []).map((error) => (
                <p key={error}>{error}</p>
              ))}
            </AlertDescription>
          </Alert>
        )}
        {checks.length > 0 && (
          <div className="flex flex-col gap-4 print:hidden">
            {blocked && <LicenseBanner runId={runId} />}
            <ResultGlance runId={runId} checks={checks} blocked={blocked} />
            <TodoChart metrics={metrics} />
            <UsageCharts metrics={metrics} />
          </div>
        )}
        {/* Print: the full text of every check (on screen each check has its own page) */}
        <div className="hidden flex-col gap-4 print:flex">
          {checks.map((result) => (
            <CheckCard key={result.check} result={result} sourcesOpen />
          ))}
        </div>
        {snapshots.length > 0 && (
          <p className="text-base text-muted-foreground">
            {t("snapshotsUsed", {
              list: snapshots.map(([file, asOf]) => `${file} (${asOf})`).join(", "),
            })}
          </p>
        )}
        <p className="text-base font-medium">{disclaimer}</p>
      </CardContent>
    </Card>
  );
}
