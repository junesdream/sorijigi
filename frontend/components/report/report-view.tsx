import { PrintControls } from "@/components/report/print-controls";
import { CheckCard } from "@/components/report/check-card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { components } from "@/lib/api-types";
import { REPORT_STATUS_LABELS } from "@/lib/labels";

type Report = components["schemas"]["Report"];

function formatReviewedAt(value: string): string {
  return `${value.slice(0, 16).replace("T", " ")} UTC`;
}

// Read-only report, used for the draft (while the review is pending) and the final report.
export function ReportView({ report }: { report: Report }) {
  const final = report.status !== "draft";
  const snapshots = Object.entries(report.policy_as_of ?? {});
  return (
    <Card className="w-full" data-testid="report">
      <CardHeader className="flex-row flex-wrap items-center gap-3">
        <CardTitle className="flex-1">{final ? "Final report" : "Draft report"}</CardTitle>
        <Badge variant="secondary">{REPORT_STATUS_LABELS[report.status]}</Badge>
        {final && <PrintControls />}
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <p className="hidden text-sm print:block">
          {report.track.title} — {report.track.artist}
        </p>
        {final && (
          <Alert
            variant={report.status === "rejected" ? "destructive" : "default"}
            data-testid="reviewed-note"
          >
            <AlertDescription>
              <p className="font-medium">
                {report.status === "rejected" ? "Rejected by reviewer" : "Reviewed by a human"}
              </p>
              {report.reviewed_at && <p>Reviewed {formatReviewedAt(report.reviewed_at)}</p>}
              {report.reviewer_comment && (
                <p>{report.status === "rejected" ? "Reason" : "Comment"}: {report.reviewer_comment}</p>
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
        {(report.checks ?? []).map((result) => (
          <CheckCard key={result.check} result={result} sourcesOpen={!final} />
        ))}
        {snapshots.length > 0 && (
          <p className="text-xs text-muted-foreground">
            Policy snapshots used: {snapshots.map(([file, asOf]) => `${file} (${asOf})`).join(", ")}
          </p>
        )}
        <p className="text-sm font-medium">{report.disclaimer}</p>
      </CardContent>
    </Card>
  );
}
