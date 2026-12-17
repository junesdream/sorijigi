"use client";

import { useLocale, useTranslations } from "next-intl";

import { Link, getPathname, usePathname } from "@/i18n/navigation";
import { LOCALE_NAMES, routing, type Locale } from "@/i18n/routing";

// Three links to the same page in the other languages (not a menu: one click, nothing hidden,
// and a link works without script). Each language is written in its own name. The proxy
// remembers the choice in a cookie (NEXT_LOCALE), so the next visit to "/" opens in that
// language.
//
// A plain click loads the page again instead of a client-side navigation: Next keeps the pages it
// left in memory (hidden), and a hidden page of the other language would stay next to the new one
// with the same element ids, so a label could focus the hidden field. The reload also writes the
// cookie first, because the unprefixed English URL would otherwise be sent back to the language
// of the old cookie. The form drafts live in sessionStorage and survive it, the session is a cookie.
function switchTo(event: React.MouseEvent, locale: Locale, pathname: string) {
  if (event.defaultPrevented || event.button !== 0) return;
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return; // new tab/window
  event.preventDefault();
  document.cookie = `NEXT_LOCALE=${locale}; path=/; max-age=31536000; samesite=lax`;
  const { search, hash } = window.location;
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a reload is the point
  window.location.assign(`${getPathname({ href: pathname, locale })}${search}${hash}`);
}

export function LanguageSwitch() {
  const t = useTranslations("shell.language");
  const current = useLocale();
  const pathname = usePathname();
  return (
    <nav aria-label={t("label")} className="flex justify-center gap-x-3 text-base">
      {routing.locales.map((locale: Locale) => (
        <Link
          key={locale}
          href={pathname}
          locale={locale}
          lang={locale}
          hrefLang={locale}
          onClick={(event) => switchTo(event, locale, pathname)}
          aria-current={locale === current ? "true" : undefined}
          className="rounded underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring aria-[current=true]:font-medium aria-[current=true]:underline"
        >
          {LOCALE_NAMES[locale]}
        </Link>
      ))}
    </nav>
  );
}

// The same names without the current marker: the Suspense fallback of the header.
export function LanguageSwitchFallback() {
  const t = useTranslations("shell.language");
  return (
    <nav aria-label={t("label")} className="flex justify-center gap-x-3 text-base">
      {routing.locales.map((locale: Locale) => (
        <span key={locale} lang={locale}>{LOCALE_NAMES[locale]}</span>
      ))}
    </nav>
  );
}
