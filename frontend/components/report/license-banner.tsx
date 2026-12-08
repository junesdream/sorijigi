import { Lock } from "lucide-react";
import Link from "next/link";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

// Above "Result at a glance" when the AI tool's license does not allow earning money: the first
// thing to read, because the platform results below cannot change it.
export function LicenseBanner({ runId }: { runId: string }) {
  return (
    <Alert variant="destructive" className="border-destructive/60 bg-destructive/15" data-testid="license-banner">
      <Lock aria-hidden />
      <AlertTitle className="font-semibold">Monetization is blocked by the AI tool license</AlertTitle>
      <AlertDescription className="flex flex-col items-start gap-1">
        <p>
          The license does not allow earning money with this track, so the platform results below
          do not change that.
        </p>
        <p data-testid="license-what-now">
          What now: check the tool&apos;s plan and terms, use another tool, or release without earning
          money.
        </p>
        <Link
          href={`/runs/${runId}/checks/license`}
          className="rounded font-medium underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          Read why
        </Link>
      </AlertDescription>
    </Alert>
  );
}
