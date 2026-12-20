"use client";

import { Suspense } from "react";

import { AccountMenu } from "@/components/header/account-menu";
import { LanguageMenu, LanguageMenuFallback } from "@/components/header/language-menu";

// The bar across the top of the window, as in most apps: language and account at its right
// end with the usual side padding, outside the centered column of the page (the layout renders
// it once, so it does not flash on a page change). One row on a 390 px phone (short language
// code, the account as an icon).
export function TopBar() {
  return (
    <div
      className="w-full border-b border-white/10 bg-black/45 backdrop-blur-sm print:hidden"
      data-testid="top-bar"
    >
      <div className="flex min-h-14 items-center justify-end gap-2 px-4 py-2.5 sm:px-6 lg:px-8">
        <Suspense fallback={<LanguageMenuFallback />}>
          <LanguageMenu />
        </Suspense>
        <AccountMenu />
      </div>
    </div>
  );
}
