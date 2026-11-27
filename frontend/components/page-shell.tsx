import type { ReactNode } from "react";

import { ThemeToggle } from "@/components/theme-toggle";

// One centered column with the app title, shared by all pages.
export function PageShell({ children }: { children: ReactNode }) {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col items-center gap-8 px-4 py-10">
      <header className="relative w-full text-center print:hidden">
        <h1 className="px-12 text-2xl font-semibold tracking-tight">
          AI Music Rights &amp; Compliance Agent
        </h1>
        <div className="absolute top-0 right-0">
          <ThemeToggle />
        </div>
      </header>
      {children}
    </main>
  );
}
