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
      <AccessCodeGate>
        <ApiStatus />
        <TrackForm />
      </AccessCodeGate>
    </PageShell>
  );
}
