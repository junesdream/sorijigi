import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";

import type { components } from "@/lib/api-types";
import { checkLabel } from "@/lib/labels";

type Check = components["schemas"]["CheckResult"]["check"];

const LINK =
  "inline-flex min-h-9 items-center gap-1 rounded text-sm text-neon-cyan underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";

// Back to the report, and previous / next check in the order of the report.
export function CheckNav({
  runId, previous, next, position,
}: {
  runId: string;
  previous: Check | null;
  next: Check | null;
  position: string;
}) {
  return (
    <nav aria-label="Checks" className="flex w-full flex-wrap items-center gap-x-4 gap-y-1 print:hidden">
      <Link href={`/runs/${runId}`} className={LINK} data-testid="back-to-report">
        <ChevronLeft className="size-4" aria-hidden /> Back to report
      </Link>
      <span className="ml-auto text-sm text-muted-foreground">{position}</span>
      <div className="flex w-full justify-between gap-3 sm:w-auto sm:justify-start">
        {previous ? (
          <Link href={`/runs/${runId}/checks/${previous}`} className={LINK} data-testid="prev-check" rel="prev">
            <ChevronLeft className="size-4" aria-hidden />
            <span className="sr-only">Previous check: </span>
            {checkLabel(previous)}
          </Link>
        ) : (
          <span />
        )}
        {next && (
          <Link href={`/runs/${runId}/checks/${next}`} className={LINK} data-testid="next-check" rel="next">
            <span className="sr-only">Next check: </span>
            {checkLabel(next)}
            <ChevronRight className="size-4" aria-hidden />
          </Link>
        )}
      </div>
    </nav>
  );
}
