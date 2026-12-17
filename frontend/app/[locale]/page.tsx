import { AuthGate } from "@/components/auth/auth-gate";
import { ApiStatus } from "@/components/api-status";
import { HomeIntro } from "@/components/home/home-intro";
import { ModeCards } from "@/components/home/mode-cards";
import { StepsRow } from "@/components/home/steps-row";
import { PageShell } from "@/components/page-shell";
import { NARROW } from "@/lib/layout";
import { TrackForm } from "@/components/track-form/track-form";

export default function Home() {
  return (
    <PageShell width="wide">
      <HomeIntro />
      <ModeCards />
      <StepsRow />
      {/* The anchor of the "Check one track" card; it also holds the login gate. */}
      <div id="new-check" className="flex w-full scroll-mt-6 flex-col items-center gap-8">
        <AuthGate>
          <div className={`${NARROW} flex flex-col gap-8`}>
            <ApiStatus />
            <TrackForm />
          </div>
        </AuthGate>
      </div>
    </PageShell>
  );
}
