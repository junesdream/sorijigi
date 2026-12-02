import Link from "next/link";

import { AccessCodeGate } from "@/components/access-code-gate";
import { ApiStatus } from "@/components/api-status";
import { HowItWorks } from "@/components/how-it-works";
import { PageShell } from "@/components/page-shell";
import { TrackForm } from "@/components/track-form/track-form";

export const metadata = { title: "New check" };

export default function Home() {
  return (
    <PageShell>
      <HowItWorks />
      <p className="text-sm text-muted-foreground">
        Checking a whole release?{" "}
        <Link
          href="/catalog"
          className="rounded underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          Upload a catalog (CSV)
        </Link>
      </p>
      <p className="text-sm text-muted-foreground">
        Are the policy snapshots still current?{" "}
        <Link
          href="/policies"
          className="rounded underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          Policy watcher
        </Link>
      </p>
      <AccessCodeGate>
        <ApiStatus />
        <TrackForm />
      </AccessCodeGate>
    </PageShell>
  );
}
