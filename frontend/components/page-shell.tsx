"use client";

import { useTranslations } from "next-intl";
import { Suspense, type ReactNode } from "react";

import { AccountBar } from "@/components/auth/account-bar";
import { LanguageSwitch, LanguageSwitchFallback } from "@/components/language-switch";
import { Logo } from "@/components/logo";
import { SiteNav, SiteNavFallback } from "@/components/site-nav";
import { APP_NAME, APP_WORDMARK } from "@/lib/brand";

// Both seals have the same size; it shrinks with the screen so seals and title fit at 390 px.
const SEAL_SIZE = "size-[clamp(2rem,10vw,3.25rem)] shrink-0";

// The standard container: 1152 px (max-w-6xl, padding included), centered, with a side padding that
// grows with the screen (a phone keeps its 16 px). Text and forms inside it cap themselves
// (`NARROW`, `lib/layout.ts`), so a long line never gets wider than it reads well. `narrow` is for
// the pages that are mostly text (help, one check): one readable column.
const WIDTHS = {
  narrow: "max-w-2xl px-4",
  wide: "max-w-6xl px-4 sm:px-6 lg:px-10",
} as const;

// One centered column with the app name, shared by all pages. `wide` is for pages with cards or a
// table (home, run, catalog, history, policies).
export function PageShell({
  children, width = "narrow",
}: {
  children: ReactNode;
  width?: keyof typeof WIDTHS;
}) {
  const t = useTranslations("shell");
  return (
    <main
      className={`mx-auto flex w-full flex-1 flex-col items-center gap-8 py-10 ${WIDTHS[width]}`}
    >
      <header className="flex w-full flex-col gap-3 text-center print:hidden">
        {/* The text of the header sits on a soft dark backdrop; the rainbow line does not. */}
        <div className="text-backdrop mx-auto flex w-fit max-w-full flex-col gap-3 px-6 py-3">
          <div className="flex flex-col gap-1">
            <div className="flex items-center justify-center gap-3">
              <Logo seal="sori" waves className={SEAL_SIZE} />
              <h1 className="neon-title-rainbow font-[family-name:var(--font-dokdo)] text-[clamp(3.25rem,16vw,5rem)] leading-none font-normal">
                {APP_NAME}
              </h1>
              <Logo seal="jigi" className={SEAL_SIZE} />
            </div>
            {/* Two lines, not one with a dot: the name and its meaning, then what the app is. */}
            <p className="flex flex-col text-base text-muted-foreground" data-testid="header-subtitle">
              <span className="neon-sign mx-auto text-xl tracking-wide">
                {APP_WORDMARK} ({t("meaning")})
              </span>
              <span>{t("subtitle")}</span>
            </p>
          </div>
          <Suspense fallback={<SiteNavFallback />}>
            <SiteNav />
          </Suspense>
          <Suspense fallback={<LanguageSwitchFallback />}>
            <LanguageSwitch />
          </Suspense>
          <AccountBar />
        </div>
        <div className="neon-rainbow mt-2" aria-hidden="true" />
      </header>
      {children}
    </main>
  );
}
