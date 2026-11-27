import { AccessCodeGate } from "@/components/access-code-gate";
import { ApiStatus } from "@/components/api-status";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col items-center gap-8 px-4 py-10">
      <header className="text-center">
        <h1 className="text-2xl font-semibold tracking-tight">
          AI Music Rights &amp; Compliance Agent
        </h1>
      </header>
      <AccessCodeGate>
        <ApiStatus />
      </AccessCodeGate>
    </main>
  );
}
