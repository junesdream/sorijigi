import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import type { RunError } from "@/lib/run-error";

// The message under the timeline for the state the run is in.
export function RunBanner({
  status, streaming, error, reportStatus, onReload,
}: {
  status: string;
  reportStatus?: string;
  streaming: boolean;
  error: RunError | null;
  onReload: () => void;
}) {
  return (
    <div className="flex w-full flex-col gap-4">
      {error && (
        <Alert variant="destructive">
          <AlertTitle>{error.kind === "conflict" ? "Already streaming" : "Error"}</AlertTitle>
          <AlertDescription className="flex flex-col items-start gap-3">
            <p>{error.message}</p>
            {error.kind === "conflict" && (
              <Button variant="outline" size="sm" onClick={onReload}>
                Reload
              </Button>
            )}
          </AlertDescription>
        </Alert>
      )}
      {!streaming && status === "interrupted" && (
        <Alert>
          <AlertDescription>The run was stopped. Finished steps are kept; Resume continues.</AlertDescription>
        </Alert>
      )}
      {!streaming && status === "running" && (
        <Alert>
          <AlertDescription>This run is streaming in another tab.</AlertDescription>
        </Alert>
      )}
      {status === "done" && reportStatus && reportStatus !== "draft" && (
        <Alert data-testid="what-now">
          <AlertTitle>What now?</AlertTitle>
          <AlertDescription>
            {reportStatus === "rejected"
              ? "You rejected this report. Start a new check when you are ready."
              : "The report is final. Prepare your upload pack below, then use it when you upload."}
          </AlertDescription>
        </Alert>
      )}
      {status === "review_required" && (
        <Alert>
          <AlertTitle>Ready for your review</AlertTitle>
          <AlertDescription className="flex flex-col items-start gap-2">
            <p>The draft report is complete and waits for your decision.</p>
            <a
              href="#review"
              className="rounded font-medium underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            >
              Go to your review
            </a>
          </AlertDescription>
        </Alert>
      )}
    </div>
  );
}
