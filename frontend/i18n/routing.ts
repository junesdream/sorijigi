import { defineRouting } from "next-intl/routing";

// English is the default and has no URL prefix (so every existing link, bookmark and test keeps
// working); German and Korean live under /de and /ko. The choice is remembered in the
// NEXT_LOCALE cookie by the proxy (proxy.ts).
export const routing = defineRouting({
  locales: ["en", "de", "ko"],
  defaultLocale: "en",
  localePrefix: "as-needed",
});

export type Locale = (typeof routing.locales)[number];

// What the language switch shows: each language in its own name, the same in every language.
export const LOCALE_NAMES: Record<Locale, string> = {
  en: "English",
  de: "Deutsch",
  ko: "한국어",
};
