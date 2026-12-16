"use client";

import { useTranslations } from "next-intl";

import { Link, usePathname } from "@/i18n/navigation";

const LINKS = [
  { href: "/", key: "home" },
  { href: "/catalog", key: "catalog" },
  { href: "/history", key: "history" },
  { href: "/policies", key: "policies" },
  { href: "/help", key: "help" },
] as const;

function NavLinks({ isCurrent }: { isCurrent: (href: string) => boolean }) {
  const t = useTranslations("shell.nav");
  return (
    <nav aria-label={t("label")} className="flex flex-wrap justify-center gap-x-5 gap-y-1 text-base">
      {LINKS.map(({ href, key }) => (
        <Link
          key={href}
          href={href}
          aria-current={isCurrent(href) ? "page" : undefined}
          className="rounded underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring aria-[current=page]:font-medium aria-[current=page]:underline"
        >
          {t(key)}
        </Link>
      ))}
    </nav>
  );
}

// Same links on every page; the current section is marked (a run page belongs to Home).
// usePathname() is only known at request time on a dynamic route (/runs/[id]), so the caller
// wraps this in <Suspense fallback={<SiteNavFallback />}> (Cache Components).
export function SiteNav() {
  const pathname = usePathname();
  const isCurrent = (href: string) =>
    href === "/"
      ? !LINKS.some((link) => link.href !== "/" && pathname.startsWith(link.href))
      : pathname === href || pathname.startsWith(`${href}/`);
  return <NavLinks isCurrent={isCurrent} />;
}

// The same links without the current marker: the Suspense fallback, so nothing shifts when the
// real nav replaces it (the marker only changes weight and underline).
export function SiteNavFallback() {
  return <NavLinks isCurrent={() => false} />;
}
