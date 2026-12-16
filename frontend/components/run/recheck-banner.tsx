"use client";

import { useTranslations } from "next-intl";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import type { components } from "@/lib/api-types";
import { formatTimestamp } from "@/lib/format";
import { Link } from "@/i18n/navigation";

type Reason = components["schemas"]["RecheckReason"];

// Shown when a person accepted a relevant policy change that this run's report cites. The
// report itself is unchanged: starting a new run checks the track against the current policy.
export function RecheckBanner({ reasons }: { reasons: Reason[] }) {
  const t = useTranslations("run.recheck");
  return (
    <Alert data-testid="recheck-banner" className="w-full print:hidden">
      <AlertTitle>{t("title")}</AlertTitle>
      <AlertDescription className="flex flex-col gap-3">
        <p>{t("body")}</p>
        <ul className="flex flex-col gap-2">
          {reasons.map((reason) => (
            <li key={`${reason.file}-${reason.check_id}`} className="flex flex-col">
              <span className="font-medium">
                {reason.title ?? reason.file}
                {reason.source ? ` (${reason.source})` : ""}
              </span>
              <span>{reason.summary}</span>
              <span className="text-base text-muted-foreground">
                {t.rich("marked", {
                  time: formatTimestamp(reason.marked_at),
                  link: (chunks) => (
                    <Link href="/policies" className="underline underline-offset-4">
                      {chunks}
                    </Link>
                  ),
                })}
              </span>
            </li>
          ))}
        </ul>
      </AlertDescription>
    </Alert>
  );
}
