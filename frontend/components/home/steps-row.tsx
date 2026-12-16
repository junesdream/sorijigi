"use client";

import { useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";

const STEPS = ["describe", "check", "read", "pack"] as const;

// The whole path in one row (one per line on a phone), and the way to the help page.
export function StepsRow() {
  const t = useTranslations("home.steps");
  return (
    <section className="flex w-full flex-col gap-3">
      <ol aria-label={t("label")} className="flex w-full flex-col gap-2 text-left text-base sm:flex-row sm:gap-3">
        {STEPS.map((step, index) => (
          <li key={step} className="neon-box flex flex-1 items-start gap-3 rounded-lg border p-3">
            <span className="neon-step flex size-6 shrink-0 items-center justify-center rounded-full text-sm">
              {index + 1}
            </span>
            <span>{t(step)}</span>
          </li>
        ))}
      </ol>
      <p className="text-backdrop mx-auto w-fit px-4 py-1 text-base">
        {t.rich("newHere", {
          help: (chunks) => (
            <Link
              href="/help"
              className="rounded underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            >
              {chunks}
            </Link>
          ),
        })}
      </p>
    </section>
  );
}
