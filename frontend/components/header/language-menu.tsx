"use client";

import { GlobeIcon } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Link, getPathname, usePathname } from "@/i18n/navigation";
import { LOCALE_NAMES, routing, type Locale } from "@/i18n/routing";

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

// The globe of the top bar: the current language as a short code, the three languages (each in its
// own name) in a menu. The items are links to the same page in the other language, so a middle
// click or "open in new tab" works; the proxy remembers the choice in the NEXT_LOCALE cookie.
// usePathname() needs request data on a dynamic route: the caller wraps this in Suspense with
// <LanguageMenuFallback />.
export function LanguageMenu() {
  const t = useTranslations("shell.language");
  const current = useLocale() as Locale;
  const pathname = usePathname();
  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          aria-label={t("menu", { language: LOCALE_NAMES[current] })}
          data-testid="language-menu"
        >
          <GlobeIcon aria-hidden="true" />
          <span className="uppercase">{current}</span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" aria-label={t("label")}>
        {routing.locales.map((locale: Locale) => (
          <DropdownMenuItem key={locale} asChild>
            <Link
              href={pathname}
              locale={locale}
              lang={locale}
              hrefLang={locale}
              aria-current={locale === current ? "true" : undefined}
              onClick={(event) => switchTo(event, locale, pathname)}
              className="cursor-pointer aria-[current=true]:font-medium"
            >
              {LOCALE_NAMES[locale]}
            </Link>
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

// The same button, not yet a menu: the Suspense fallback, so nothing shifts when it is replaced.
export function LanguageMenuFallback() {
  const current = useLocale();
  return (
    <Button variant="ghost" size="sm" disabled aria-hidden="true" tabIndex={-1}>
      <GlobeIcon aria-hidden="true" />
      <span className="uppercase">{current}</span>
    </Button>
  );
}
