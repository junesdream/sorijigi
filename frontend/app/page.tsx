import { AccessCodeGate } from "@/components/access-code-gate";
import { ApiStatus } from "@/components/api-status";
import { PageShell } from "@/components/page-shell";
import { TrackForm } from "@/components/track-form/track-form";

export default function Home() {
  return (
    <PageShell>
      <AccessCodeGate>
        <ApiStatus />
        <TrackForm />
      </AccessCodeGate>
    </PageShell>
  );
}
