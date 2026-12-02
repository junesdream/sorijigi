import Link from "next/link";

import { AccessCodeGate } from "@/components/access-code-gate";
import { PageShell } from "@/components/page-shell";
import { PoliciesScreen } from "@/components/policies/policies-screen";

export const metadata = { title: "Policy watcher" };

export default function PoliciesPage() {
  return (
    <PageShell wide>
      <Link
        href="/"
        className="self-start rounded text-sm underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
      >
        Check a single track
      </Link>
      <AccessCodeGate>
        <PoliciesScreen />
      </AccessCodeGate>
    </PageShell>
  );
}
