import { HelpScreen } from "@/components/help/help-screen";
import { PageShell } from "@/components/page-shell";
import { pageMetadata } from "@/lib/page-metadata";

export async function generateMetadata({ params }: PageProps<"/[locale]/help">) {
  return pageMetadata(params, "help");
}

// No access code here: a newcomer can read this before they have one.
export default function HelpPage() {
  return (
    <PageShell>
      <HelpScreen />
    </PageShell>
  );
}
