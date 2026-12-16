"use client";

import { Equalizer, Loading } from "@/components/equalizer";
import { ChangeCard } from "@/components/policies/change-card";
import { SnapshotTable } from "@/components/policies/snapshot-table";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { formatCost, formatTimestamp } from "@/lib/format";
import { usePolicyCheck } from "@/lib/use-policy-check";

// The policy watcher page: start a check, poll it, read per snapshot what changed and decide on
// the changes the model judged relevant.
export function PoliciesScreen() {
  const { check, loaded, error, starting, run, review } = usePolicyCheck();
  const running = check?.status === "running";
  const relevant = (check?.snapshots ?? []).filter((s) => s.assessment?.relevant);
  const open = relevant.filter((s) => !s.review).length;
  const summary = check?.summary;

  return (
    <div className="flex w-full flex-col gap-6">
      <div className="flex flex-col gap-3">
        <p className="text-base text-muted-foreground">
          The answers are only as current as the stored policy snapshots. The watcher compares each
          snapshot with its live page and a model judges whether a difference matters for AI
          disclosure or monetization. It only reports: nothing is edited or re-ingested. Informational,
          not legal advice.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={() => void run()} disabled={starting || running || !loaded}>
            {starting || running ? <><Equalizer size="xs" />Checking…</> : "Run policy check"}
          </Button>
          {check && (
            <span className="text-sm text-muted-foreground" data-testid="check-meta">
              Latest check {formatTimestamp(check.created_at)} · model {check.model}
              {check.status === "done" && ` · cost ${formatCost(check.cost_usd)}`}
            </span>
          )}
        </div>
      </div>

      {error && (
        <Alert variant="destructive" role="alert">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      {!loaded && !error && <Loading />}
      {loaded && !check && !error && (
        <p className="text-base text-muted-foreground" data-testid="no-check">
          No check has been run yet.
        </p>
      )}
      {running && (
        <Alert aria-live="polite" data-testid="check-running">
          <AlertDescription className="flex items-center gap-3">
            <Equalizer size="md" tone="neon" />
            Fetching the live pages and comparing them. This takes a few seconds up to about a minute.
          </AlertDescription>
        </Alert>
      )}
      {check?.status === "error" && (
        <Alert variant="destructive" data-testid="check-error">
          <AlertTitle>The check failed</AlertTitle>
          <AlertDescription>{check.error ?? "Unknown error."}</AlertDescription>
        </Alert>
      )}

      {check?.status === "done" && summary && (
        <>
          <p className="text-base" data-testid="check-summary">
            {summary.total} snapshots: {summary.unchanged} unchanged, {summary.changed} changed (
            {summary.relevant} relevant), {summary.not_comparable} not comparable, {summary.errors} with
            an error.
          </p>
          <SnapshotTable snapshots={check.snapshots ?? []} />
          {relevant.length > 0 && (
            <section className="flex flex-col gap-4" aria-labelledby="relevant-heading">
              <h2 id="relevant-heading" className="text-lg font-semibold">
                Relevant changes{open > 0 ? ` · ${open} to review` : ""}
              </h2>
              {relevant.map((snapshot) => (
                <ChangeCard key={snapshot.file} snapshot={snapshot} onReview={review} />
              ))}
            </section>
          )}
          {relevant.length === 0 && (
            <p className="text-base text-muted-foreground" data-testid="no-relevant">
              No change that needs a review.
            </p>
          )}
        </>
      )}
    </div>
  );
}
