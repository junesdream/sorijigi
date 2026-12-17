import { HelpScreen } from "@/components/help/help-screen";
import { PageShell } from "@/components/page-shell";
import { pageMetadata } from "@/lib/page-metadata";

export async function generateMetadata({ params }: PageProps<"/[locale]/help">) {
  return pageMetadata(params, "help");
}

// No login here: a newcomer can read this before they have an account.
export default function HelpPage() {
  return (
    <PageShell>
      <HelpScreen />
    </PageShell>
  );
}
