"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Home" },
  { href: "/catalog", label: "Catalog" },
  { href: "/history", label: "History" },
  { href: "/policies", label: "Policy watcher" },
  { href: "/help", label: "Help" },
] as const;

function NavLinks({ isCurrent }: { isCurrent: (href: string) => boolean }) {
  return (
    <nav aria-label="Main" className="flex flex-wrap justify-center gap-x-5 gap-y-1 text-base">
      {LINKS.map(({ href, label }) => (
        <Link
          key={href}
          href={href}
          aria-current={isCurrent(href) ? "page" : undefined}
          className="rounded underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring aria-[current=page]:font-medium aria-[current=page]:underline"
        >
          {label}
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
