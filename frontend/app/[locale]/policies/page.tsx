import { AccessCodeGate } from "@/components/access-code-gate";
import { PageShell } from "@/components/page-shell";
import { pageMetadata } from "@/lib/page-metadata";
import { PoliciesScreen } from "@/components/policies/policies-screen";

export async function generateMetadata({ params }: PageProps<"/[locale]/policies">) {
  return pageMetadata(params, "policies");
}

export default function PoliciesPage() {
  return (
    <PageShell width="wide">
      <AccessCodeGate>
        <PoliciesScreen />
      </AccessCodeGate>
    </PageShell>
  );
}
