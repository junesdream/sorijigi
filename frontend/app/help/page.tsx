import { HelpScreen } from "@/components/help/help-screen";
import { PageShell } from "@/components/page-shell";

export const metadata = { title: "Help" };

// No access code here: a newcomer can read this before they have one.
export default function HelpPage() {
  return (
    <PageShell>
      <HelpScreen />
    </PageShell>
  );
}
