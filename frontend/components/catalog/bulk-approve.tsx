"use client";

import { useTranslations } from "next-intl";

import { Equalizer } from "@/components/equalizer";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import type { CatalogViewData } from "@/lib/fetch-catalog";
import { useReviewProblemText } from "@/lib/submit-review";
import { useBulkApprove } from "@/lib/use-bulk-approve";

// "Approve all clean tracks": the tracks that wait for review and have only "allowed" verdicts,
// no failed check and no license block are approved in one go, after a confirmation with the
// number. Every other track stays for its own review.
export function BulkApprove({
  view, running, onDone,
}: {
  view: CatalogViewData;
  running: boolean;
  onDone: () => void;
}) {
  const t = useTranslations("catalog.bulk");
  const problemText = useReviewProblemText();
  const { state, start, confirm, dismiss } = useBulkApprove(view.tracks, onDone);
  const waiting = view.tracks.filter((t) => t.status === "review_required").length;
  if (waiting === 0 && state.phase === "idle") return null;

  return (
    <div className="flex w-full flex-col gap-3" data-testid="bulk-approve">
      {state.phase === "idle" || state.phase === "checking" ? (
        <div>
          <Button
            variant="outline"
            disabled={running || state.phase === "checking"}
            onClick={() => void start()}
            data-testid="bulk-approve-button"
          >
            {state.phase === "checking" ? <><Equalizer size="xs" />{t("looking")}</> : t("button")}
          </Button>
        </div>
      ) : null}

      {state.phase === "none" && (
        <Alert data-testid="bulk-none">
          <AlertDescription className="flex flex-col items-start gap-2">
            <p>{t("none", { waiting: state.waiting })}</p>
            <Button variant="outline" size="sm" onClick={dismiss}>{t("close")}</Button>
          </AlertDescription>
        </Alert>
      )}

      {state.phase === "confirm" && (
        <Alert className="border-neon-cyan/60" data-testid="bulk-confirm">
          <AlertTitle className="font-semibold">
            {t("confirmTitle", { count: state.clean.length })}
          </AlertTitle>
          <AlertDescription className="flex flex-col items-start gap-2">
            <p>
              {t("confirmBody", { count: state.clean.length, comment: t("comment") })}
              {state.others > 0 && ` ${t("confirmOthers", { others: state.others })}`}
            </p>
            <ul className="list-disc pl-5" data-testid="bulk-titles">
              {state.clean.map((track) => <li key={track.runId}>{track.title}</li>)}
            </ul>
            <div className="flex gap-2">
              <Button size="sm" onClick={() => void confirm()} data-testid="bulk-confirm-button">
                {t("confirmButton", { count: state.clean.length })}
              </Button>
              <Button size="sm" variant="ghost" onClick={dismiss}>{t("cancel")}</Button>
            </div>
          </AlertDescription>
        </Alert>
      )}

      {state.phase === "approving" && (
        <Alert data-testid="bulk-progress">
          <AlertDescription className="flex items-center gap-3">
            <Equalizer size="md" tone="neon" />
            {t("approving", { done: state.done, total: state.total })}
          </AlertDescription>
        </Alert>
      )}

      {state.phase === "result" && (
        <Alert
          variant={state.failures.length > 0 ? "destructive" : "default"}
          data-testid="bulk-result"
        >
          <AlertDescription className="flex flex-col items-start gap-2">
            <p>{t("approved", { count: state.approved })}</p>
            {state.failures.map((failure) => (
              <p key={failure.title}>{failure.title}: {problemText(failure.problem)}</p>
            ))}
            {state.stopped && <p>{t("stopped")}</p>}
            <Button variant="outline" size="sm" onClick={dismiss}>{t("close")}</Button>
          </AlertDescription>
        </Alert>
      )}
    </div>
  );
}
