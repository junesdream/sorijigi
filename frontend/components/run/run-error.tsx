"use client";

import { useTranslations } from "next-intl";

import { useRunErrorText } from "@/components/run/use-run-error-text";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Link } from "@/i18n/navigation";
import type { RunError } from "@/lib/run-error";

// The run could not be loaded at all: unknown id, API down, or another failure.
export function RunLoadError({ error, onRetry }: { error: RunError; onRetry: () => void }) {
  const t = useTranslations("run.loadError");
  const errorText = useRunErrorText();
  return (
    <Alert variant="destructive" className="w-full" data-testid="run-error">
      <AlertTitle>{error.kind === "not_found" ? t("notFoundTitle") : errorText(error)}</AlertTitle>
      <AlertDescription className="flex flex-col items-start gap-3">
        {error.kind === "not_found" ? (
          <>
            <p>{t("notFoundBody")}</p>
            <Link href="/" className="underline underline-offset-4">
              {t("startNew")}
            </Link>
          </>
        ) : (
          <Button variant="outline" size="sm" onClick={onRetry}>
            {t("retry")}
          </Button>
        )}
      </AlertDescription>
    </Alert>
  );
}
