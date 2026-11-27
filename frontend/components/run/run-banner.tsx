import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

// The message under the timeline for the state the run is in.
export function RunBanner({
  status, streaming, error,
}: {
  status: string;
  streaming: boolean;
  error: string | null;
}) {
  return (
    <div className="flex w-full flex-col gap-4">
      {error && (
        <Alert variant="destructive">
          <AlertTitle>Error</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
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
        <>
          <Alert>
            <AlertTitle>Ready for human review</AlertTitle>
            <AlertDescription>The draft report is complete and waits for a decision.</AlertDescription>
          </Alert>
          <Placeholder title="Draft report and review" />
        </>
      )}
      {status === "done" && <Placeholder title="Final report" />}
    </div>
  );
}

function Placeholder({ title }: { title: string }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent className="text-sm text-muted-foreground">Coming in P6.4.</CardContent>
    </Card>
  );
}
