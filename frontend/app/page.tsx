import { AccessCodeGate } from "@/components/access-code-gate";
import { ApiStatus } from "@/components/api-status";
import { FeatureCards } from "@/components/feature-cards";
import { HowItWorks } from "@/components/how-it-works";
import { PageShell } from "@/components/page-shell";
import { TrackForm } from "@/components/track-form/track-form";

export const metadata = { title: "New check" };

export default function Home() {
  return (
    <PageShell>
      <HowItWorks />
      <FeatureCards />
      {/* The anchor of the "Single check" and "Upload pack" cards; it also holds the access gate. */}
      <div id="new-check" className="flex w-full scroll-mt-6 flex-col items-center gap-8">
        <AccessCodeGate>
          <ApiStatus />
          <TrackForm />
        </AccessCodeGate>
      </div>
    </PageShell>
  );
}
