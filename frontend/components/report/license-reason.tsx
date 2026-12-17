"use client";

import { Ban } from "lucide-react";
import { useTranslations } from "next-intl";

import { SafeMarkdown } from "@/components/safe-markdown";
import type { components } from "@/lib/api-types";
import { useLabels } from "@/lib/use-labels";

type CheckResult = components["schemas"]["CheckResult"];

// The AI tool license page when the license does not allow earning money: one box with the
// answer and the model's reason, instead of the monetization line, the note and the "first
// answered" hint side by side. The reason is the model's own monetization note.
export function LicenseReason({ result }: { result: CheckResult }) {
  const t = useTranslations("report.licenseReason");
  const labels = useLabels();
  const note = result.monetization_note.trim();
  return (
    <div
      className="flex flex-col gap-1 rounded-lg border border-destructive/60 bg-destructive/15 p-3 text-base"
      data-testid="license-reason"
    >
      <p className="flex items-center gap-2 font-semibold text-destructive">
        <Ban className="size-5 shrink-0" aria-hidden />
        {t("monetization", { value: labels.monetization(result.monetization) })}
      </p>
      <div>
        <SafeMarkdown>{note || t("fallback")}</SafeMarkdown>
      </div>
      <p className="text-base text-muted-foreground">
        {result.intended_monetization ? t("plan") : t("noPlan")}
      </p>
    </div>
  );
}
