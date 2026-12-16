"use client";

import { Lock } from "lucide-react";
import { useTranslations } from "next-intl";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Link } from "@/i18n/navigation";

// Above "Result at a glance" when the AI tool's license does not allow earning money: the first
// thing to read, because the platform results below cannot change it.
export function LicenseBanner({ runId }: { runId: string }) {
  const t = useTranslations("report.licenseBanner");
  return (
    <Alert variant="destructive" className="border-destructive/60 bg-destructive/15" data-testid="license-banner">
      <Lock aria-hidden />
      <AlertTitle className="font-semibold">{t("title")}</AlertTitle>
      <AlertDescription className="flex flex-col items-start gap-1">
        <p>{t("body")}</p>
        <p data-testid="license-what-now">
          {t("whatNow")}
        </p>
        <Link
          href={`/runs/${runId}/checks/license`}
          className="rounded font-medium underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          {t("readWhy")}
        </Link>
      </AlertDescription>
    </Alert>
  );
}
