import { AccessCodeGate } from "@/components/access-code-gate";
import { HistoryScreen } from "@/components/history/history-screen";
import { PageShell } from "@/components/page-shell";

export const metadata = { title: "History" };

export default function HistoryPage() {
  return (
    <PageShell width="wide">
      <AccessCodeGate>
        <HistoryScreen />
      </AccessCodeGate>
    </PageShell>
  );
}
