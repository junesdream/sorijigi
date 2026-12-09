import { AccessCodeGate } from "@/components/access-code-gate";
import { PageShell } from "@/components/page-shell";
import { PoliciesScreen } from "@/components/policies/policies-screen";

export const metadata = { title: "Policy watcher" };

export default function PoliciesPage() {
  return (
    <PageShell width="wide">
      <AccessCodeGate>
        <PoliciesScreen />
      </AccessCodeGate>
    </PageShell>
  );
}
