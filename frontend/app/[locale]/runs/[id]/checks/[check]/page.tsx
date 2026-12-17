import { Suspense } from "react";

import { AuthGate } from "@/components/auth/auth-gate";
import { CheckScreen } from "@/components/check-page/check-screen";
import { PageShell } from "@/components/page-shell";
import { pageMetadata } from "@/lib/page-metadata";

// The check's name is only known after loading the run (the session is client-side), so the
// check screen sets the title itself; this is the title until then.
export async function generateMetadata({ params }: PageProps<"/[locale]/runs/[id]/checks/[check]">) {
  return pageMetadata(params, "check");
}

async function CheckContent({ params }: { params: Promise<{ id: string; check: string }> }) {
  const { id, check } = await params;
  return (
    <AuthGate>
      <CheckScreen runId={id} check={check} />
    </AuthGate>
  );
}

export default function CheckPage({ params }: { params: Promise<{ id: string; check: string }> }) {
  // Reading the dynamic route params happens inside Suspense (cacheComponents).
  return (
    <PageShell>
      <Suspense fallback={null}>
        <CheckContent params={params} />
      </Suspense>
    </PageShell>
  );
}
