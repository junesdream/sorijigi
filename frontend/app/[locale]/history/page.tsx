import { AuthGate } from "@/components/auth/auth-gate";
import { HistoryScreen } from "@/components/history/history-screen";
import { PageShell } from "@/components/page-shell";
import { pageMetadata } from "@/lib/page-metadata";

export async function generateMetadata({ params }: PageProps<"/[locale]/history">) {
  return pageMetadata(params, "history");
}

export default function HistoryPage() {
  return (
    <PageShell width="wide">
      <AuthGate>
        <HistoryScreen />
      </AuthGate>
    </PageShell>
  );
}
