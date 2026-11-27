import type { ReactNode } from "react";

// One centered column with the app title, shared by all pages.
export function PageShell({ children }: { children: ReactNode }) {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col items-center gap-8 px-4 py-10">
      <header className="text-center">
        <h1 className="text-2xl font-semibold tracking-tight">
          AI Music Rights &amp; Compliance Agent
        </h1>
      </header>
      {children}
    </main>
  );
}
