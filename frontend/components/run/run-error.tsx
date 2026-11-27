import Link from "next/link";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import type { RunError } from "@/lib/run-error";

// The run could not be loaded at all: unknown id, API down, or another failure.
export function RunLoadError({ error, onRetry }: { error: RunError; onRetry: () => void }) {
  return (
    <Alert variant="destructive" className="w-full" data-testid="run-error">
      <AlertTitle>{error.kind === "not_found" ? "Run not found" : error.message}</AlertTitle>
      <AlertDescription className="flex flex-col items-start gap-3">
        {error.kind === "not_found" ? (
          <>
            <p>There is no run with this id.</p>
            <Link href="/" className="underline underline-offset-4">
              Start a new check
            </Link>
          </>
        ) : (
          <Button variant="outline" size="sm" onClick={onRetry}>
            Retry
          </Button>
        )}
      </AlertDescription>
    </Alert>
  );
}
