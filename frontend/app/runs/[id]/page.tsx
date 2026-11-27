import Link from "next/link";
import { Suspense } from "react";

import { AccessCodeGate } from "@/components/access-code-gate";
import { PageShell } from "@/components/page-shell";

// Placeholder: the run view (progress, report, review) comes in P6.3.
async function RunPlaceholder({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <AccessCodeGate>
      <p className="font-mono text-sm">Run {id}</p>
      <Link href="/" className="text-sm underline underline-offset-4">
        ← Back to the form
      </Link>
    </AccessCodeGate>
  );
}

export default function RunPage({ params }: { params: Promise<{ id: string }> }) {
  // Reading the dynamic route param happens inside Suspense (cacheComponents).
  return (
    <PageShell>
      <Suspense fallback={null}>
        <RunPlaceholder params={params} />
      </Suspense>
    </PageShell>
  );
}
