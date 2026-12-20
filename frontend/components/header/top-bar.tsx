"use client";

import { Suspense } from "react";

import { AccountMenu } from "@/components/header/account-menu";
import { LanguageMenu, LanguageMenuFallback } from "@/components/header/language-menu";

// The bar above the centered logo: language and account at the top right, as in most apps. It
// stays one row on a 390 px phone (short language code, the account as an icon).
export function TopBar() {
  return (
    <div className="flex w-full items-center justify-end gap-1.5 print:hidden" data-testid="top-bar">
      <Suspense fallback={<LanguageMenuFallback />}>
        <LanguageMenu />
      </Suspense>
      <AccountMenu />
    </div>
  );
}
