"use client";

import { useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";

const CARD =
  "neon-box flex flex-col gap-2 rounded-lg p-5 text-left transition-colors hover:bg-card/80 " +
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";

// The two ways to start. "Check one track" stays on this page (the form below is the anchor
// `#new-check`, see app/[locale]/page.tsx); "Check a whole album" is the catalog page. Both are
// links, so the whole card is the target.
export function ModeCards() {
  const t = useTranslations("home.modes");
  return (
    <section aria-label={t("label")} className="grid w-full gap-3 sm:grid-cols-2">
      <a href="#new-check" className={CARD}>
        <h2 className="text-xl font-medium">{t("track.title")}</h2>
        <p className="flex-1 text-base text-muted-foreground">{t("track.description")}</p>
        <span aria-hidden="true" className="text-base text-neon-cyan">{t("track.cta")}</span>
      </a>
      <Link href="/catalog" className={CARD}>
        <h2 className="text-xl font-medium">{t("album.title")}</h2>
        <p className="flex-1 text-base text-muted-foreground">{t("album.description")}</p>
        <span aria-hidden="true" className="text-base text-neon-cyan">{t("album.cta")}</span>
      </Link>
    </section>
  );
}
