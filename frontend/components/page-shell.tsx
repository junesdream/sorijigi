import { Suspense, type ReactNode } from "react";

import { SiteNav, SiteNavFallback } from "@/components/site-nav";
import { ThemeToggle } from "@/components/theme-toggle";

// One centered column with the app title, shared by all pages. `wide` is for pages with a table.
export function PageShell({ children, wide = false }: { children: ReactNode; wide?: boolean }) {
  return (
    <main
      className={`mx-auto flex w-full flex-1 flex-col items-center gap-8 px-4 py-10 ${
        wide ? "max-w-5xl" : "max-w-2xl"
      }`}
    >
      <header className="relative flex w-full flex-col gap-3 text-center print:hidden">
        <h1 className="px-12 text-2xl font-semibold tracking-tight">
          AI Music Rights &amp; Compliance Agent
        </h1>
        <Suspense fallback={<SiteNavFallback />}>
          <SiteNav />
        </Suspense>
        <div className="absolute top-0 right-0">
          <ThemeToggle />
        </div>
      </header>
      {children}
    </main>
  );
}
