"use client";

import { useTranslations } from "next-intl";

import { Equalizer, Loading } from "@/components/equalizer";
import { ChangeCard } from "@/components/policies/change-card";
import { SnapshotTable } from "@/components/policies/snapshot-table";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { formatCost, formatTimestamp } from "@/lib/format";
import { usePolicyCheck, usePolicyProblemText } from "@/lib/use-policy-check";

// The policy watcher page: start a check, poll it, read per snapshot what changed and decide on
// the changes the model judged relevant.
export function PoliciesScreen() {
  const t = useTranslations("policies.screen");
  const problemText = usePolicyProblemText();
  const { check, loaded, error, starting, run, review } = usePolicyCheck();
  const running = check?.status === "running";
  const relevant = (check?.snapshots ?? []).filter((s) => s.assessment?.relevant);
  const open = relevant.filter((s) => !s.review).length;
  const summary = check?.summary;

  return (
    <div className="flex w-full flex-col gap-6">
      <div className="flex flex-col gap-3">
        <p className="text-base text-muted-foreground">{t("intro")}</p>
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={() => void run()} disabled={starting || running || !loaded}>
            {starting || running ? <><Equalizer size="xs" />{t("checking")}</> : t("run")}
          </Button>
          {check && (
            <span className="text-sm text-muted-foreground" data-testid="check-meta">
              {check.status === "done"
                ? t("latestWithCost", {
                  when: formatTimestamp(check.created_at), model: check.model,
                  cost: formatCost(check.cost_usd),
                })
                : t("latest", { when: formatTimestamp(check.created_at), model: check.model })}
            </span>
          )}
        </div>
      </div>

      {error && (
        <Alert variant="destructive" role="alert">
          <AlertDescription>{problemText(error)}</AlertDescription>
        </Alert>
      )}
      {!loaded && !error && <Loading />}
      {loaded && !check && !error && (
        <p className="text-base text-muted-foreground" data-testid="no-check">
          {t("noCheck")}
        </p>
      )}
      {running && (
        <Alert aria-live="polite" data-testid="check-running">
          <AlertDescription className="flex items-center gap-3">
            <Equalizer size="md" tone="neon" />
            {t("running")}
          </AlertDescription>
        </Alert>
      )}
      {check?.status === "error" && (
        <Alert variant="destructive" data-testid="check-error">
          <AlertTitle>{t("failedTitle")}</AlertTitle>
          <AlertDescription>{check.error ?? t("unknownError")}</AlertDescription>
        </Alert>
      )}

      {check?.status === "done" && summary && (
        <>
          <p className="text-base" data-testid="check-summary">
            {t("summary", {
              total: summary.total, unchanged: summary.unchanged, changed: summary.changed,
              relevant: summary.relevant, notComparable: summary.not_comparable,
              errors: summary.errors,
            })}
          </p>
          <SnapshotTable snapshots={check.snapshots ?? []} />
          {relevant.length > 0 && (
            <section className="flex flex-col gap-4" aria-labelledby="relevant-heading">
              <h2 id="relevant-heading" className="text-lg font-semibold">
                {open > 0 ? t("relevantHeadingOpen", { open }) : t("relevantHeading")}
              </h2>
              {relevant.map((snapshot) => (
                <ChangeCard key={snapshot.file} snapshot={snapshot} onReview={review} />
              ))}
            </section>
          )}
          {relevant.length === 0 && (
            <p className="text-base text-muted-foreground" data-testid="no-relevant">
              {t("noRelevant")}
            </p>
          )}
        </>
      )}
    </div>
  );
}
