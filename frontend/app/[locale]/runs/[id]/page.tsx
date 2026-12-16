import { Suspense } from "react";

import { AccessCodeGate } from "@/components/access-code-gate";
import { PageShell } from "@/components/page-shell";
import { pageMetadata } from "@/lib/page-metadata";
import { RunScreen } from "@/components/run/run-screen";

// The track title is only known after loading the run (the access code is client-side), so the
// run screen sets `Report · <title>` itself; this is the title until then.
export async function generateMetadata({ params }: PageProps<"/[locale]/runs/[id]">) {
  return pageMetadata(params, "report");
}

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
    <PageShell width="wide">
      <Suspense fallback={null}>
        <RunContent params={params} />
      </Suspense>
    </PageShell>
  );
}
