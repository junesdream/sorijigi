"use client";

import { useTranslations } from "next-intl";

import { APP_NAME, AUTHOR_NAME, AUTHOR_URL } from "@/lib/brand";

const YEAR = 2026;

// Same footer on every page (root layout). The first line is the identity, the second the
// reminder that every finding needs a human.
export function SiteFooter() {
  const t = useTranslations("shell.footer");
  return (
    <footer className="border-t bg-background px-4 py-6 text-center print:border-0">
      {/* Phones: one item per line (a dot at a line end would dangle); from sm: one line with dots. */}
      <p className="flex flex-col items-center gap-1 text-base sm:flex-row sm:flex-wrap sm:justify-center sm:gap-x-3">
        {/* the title of the header: Hangul in the brush font with the rainbow, smaller */}
        <span className="neon-title-rainbow font-[family-name:var(--font-dokdo)] text-2xl leading-none font-normal">
          {APP_NAME}
        </span>
        <span aria-hidden="true" className="hidden text-muted-foreground sm:inline">·</span>
        <span>{t("notLegalAdvice")}</span>
        <span aria-hidden="true" className="hidden text-muted-foreground sm:inline">·</span>
        <span>
          {t.rich("builtBy", {
            name: AUTHOR_NAME,
            author: (chunks) => (
              <a
                href={AUTHOR_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="neon-title-rainbow rounded font-normal tracking-widest decoration-neon-violet underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
              >
                {chunks}
              </a>
            ),
          })}
        </span>
        <span aria-hidden="true" className="hidden text-muted-foreground sm:inline">·</span>
        <span>© {YEAR}</span>
      </p>
      <p className="mx-auto mt-2 max-w-xl text-base text-muted-foreground">{t("reminder")}</p>
    </footer>
  );
}
