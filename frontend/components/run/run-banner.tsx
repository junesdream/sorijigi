"use client";

import { useTranslations } from "next-intl";

import { useRunErrorText } from "@/components/run/use-run-error-text";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import type { RunError } from "@/lib/run-error";

// The message under the timeline for the state the run is in.
export function RunBanner({
  status, streaming, reconnecting = false, error, reportStatus, onReload,
}: {
  status: string;
  reconnecting?: boolean;
  reportStatus?: string;
  streaming: boolean;
  error: RunError | null;
  onReload: () => void;
}) {
  const t = useTranslations("run.banner");
  const errorText = useRunErrorText();
  return (
    <div className="flex w-full flex-col gap-4">
      {reconnecting && (
        <Alert role="status" data-testid="run-reconnecting">
          <AlertDescription>{t("reconnecting")}</AlertDescription>
        </Alert>
      )}
      {error && (
        <Alert variant="destructive">
          <AlertTitle>{error.kind === "conflict" ? t("conflictTitle") : t("errorTitle")}</AlertTitle>
          <AlertDescription className="flex flex-col items-start gap-3">
            <p>{errorText(error)}</p>
            {error.kind === "conflict" && (
              <Button variant="outline" size="sm" onClick={onReload}>
                {t("reload")}
              </Button>
            )}
          </AlertDescription>
        </Alert>
      )}
      {!streaming && status === "interrupted" && (
        <Alert>
          <AlertDescription>{t("interrupted")}</AlertDescription>
        </Alert>
      )}
      {!streaming && status === "running" && (
        <Alert>
          <AlertDescription>{t("streamingElsewhere")}</AlertDescription>
        </Alert>
      )}
      {status === "done" && reportStatus && reportStatus !== "draft" && (
        <Alert data-testid="what-now">
          <AlertTitle>{t("whatNowTitle")}</AlertTitle>
          <AlertDescription>
            {reportStatus === "rejected" ? t("whatNowRejected") : t("whatNowFinal")}
          </AlertDescription>
        </Alert>
      )}
      {status === "review_required" && (
        <Alert>
          <AlertTitle>{t("reviewTitle")}</AlertTitle>
          <AlertDescription className="flex flex-col items-start gap-2">
            <p>{t("reviewBody")}</p>
            <a
              href="#review"
              className="rounded font-medium underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            >
              {t("reviewLink")}
            </a>
          </AlertDescription>
        </Alert>
      )}
    </div>
  );
}
