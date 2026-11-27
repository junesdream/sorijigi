import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import type { RunError } from "@/lib/run-error";

// The message under the timeline for the state the run is in.
export function RunBanner({
  status, streaming, error, onReload,
}: {
  status: string;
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
      {status === "review_required" && (
        <Alert>
          <AlertTitle>Ready for human review</AlertTitle>
          <AlertDescription>The draft report is complete and waits for a decision.</AlertDescription>
        </Alert>
      )}
    </div>
  );
}
