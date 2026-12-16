import Link from "next/link";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import type { components } from "@/lib/api-types";
import { formatTimestamp } from "@/lib/format";

type Reason = components["schemas"]["RecheckReason"];

// Shown when a person accepted a relevant policy change that this run's report cites. The
// report itself is unchanged: starting a new run checks the track against the current policy.
export function RecheckBanner({ reasons }: { reasons: Reason[] }) {
  return (
    <Alert data-testid="recheck-banner" className="w-full print:hidden">
      <AlertTitle>Needs recheck: a policy this report cites has changed</AlertTitle>
      <AlertDescription className="flex flex-col gap-3">
        <p>
          The report below is unchanged and may be out of date. Update the policy snapshot, then start
          a new check for this track.
        </p>
        <ul className="flex flex-col gap-2">
          {reasons.map((reason) => (
            <li key={`${reason.file}-${reason.check_id}`} className="flex flex-col">
              <span className="font-medium">
                {reason.title ?? reason.file}
                {reason.source ? ` (${reason.source})` : ""}
              </span>
              <span>{reason.summary}</span>
              <span className="text-base text-muted-foreground">
                Marked {formatTimestamp(reason.marked_at)} ·{" "}
                <Link href="/policies" className="underline underline-offset-4">
                  Policy watcher
                </Link>
              </span>
            </li>
          ))}
        </ul>
      </AlertDescription>
    </Alert>
  );
}
