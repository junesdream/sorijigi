import { Suspense } from "react";

import { AccessCodeGate } from "@/components/access-code-gate";
import { PageShell } from "@/components/page-shell";
import { RunScreen } from "@/components/run/run-screen";

async function RunContent({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <AccessCodeGate>
      <RunScreen runId={id} />
    </AccessCodeGate>
  );
}

export default function RunPage({ params }: { params: Promise<{ id: string }> }) {
  // Reading the dynamic route param happens inside Suspense (cacheComponents).
  return (
    <PageShell>
      <Suspense fallback={null}>
        <RunContent params={params} />
      </Suspense>
    </PageShell>
  );
}
