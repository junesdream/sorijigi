"use client";

import { Equalizer } from "@/components/equalizer";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { BULK_COMMENT } from "@/lib/bulk-approve";
import type { CatalogViewData } from "@/lib/fetch-catalog";
import { useBulkApprove } from "@/lib/use-bulk-approve";

const tracks = (count: number) => `${count} track${count === 1 ? "" : "s"}`;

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
            {state.phase === "checking" ? <><Equalizer size="xs" />Looking at the reports…</> : "Approve all clean tracks"}
          </Button>
        </div>
      ) : null}

      {state.phase === "none" && (
        <Alert data-testid="bulk-none">
          <AlertDescription className="flex flex-col items-start gap-2">
            <p>
              No track qualifies. The {tracks(state.waiting)} waiting for review have a verdict
              other than allowed, a failed check, a license that blocks monetization or a
              platform that rules out earning money (or leaves it open): review them one by one.
            </p>
            <Button variant="outline" size="sm" onClick={dismiss}>Close</Button>
          </AlertDescription>
        </Alert>
      )}

      {state.phase === "confirm" && (
        <Alert className="border-neon-cyan/60" data-testid="bulk-confirm">
          <AlertTitle className="font-semibold">Approve {tracks(state.clean.length)}?</AlertTitle>
          <AlertDescription className="flex flex-col items-start gap-2">
            <p>
              All checks of {state.clean.length === 1 ? "this track are" : "these tracks are"}{" "}
              allowed, none failed, the AI tool license does not block monetization and, where
              you want to earn money, no platform rules it out or leaves it open. Each gets the
              review comment “{BULK_COMMENT}”.
              {state.others > 0 && (
                <> The other {tracks(state.others)} waiting for review {state.others === 1 ? "stays" : "stay"} for individual review.</>
              )}
            </p>
            <ul className="list-disc pl-5" data-testid="bulk-titles">
              {state.clean.map((track) => <li key={track.runId}>{track.title}</li>)}
            </ul>
            <div className="flex gap-2">
              <Button size="sm" onClick={() => void confirm()} data-testid="bulk-confirm-button">
                Approve {tracks(state.clean.length)}
              </Button>
              <Button size="sm" variant="ghost" onClick={dismiss}>Cancel</Button>
            </div>
          </AlertDescription>
        </Alert>
      )}

      {state.phase === "approving" && (
        <Alert data-testid="bulk-progress">
          <AlertDescription className="flex items-center gap-3">
            <Equalizer size="md" tone="neon" />
            Approving {state.done} of {state.total}…
          </AlertDescription>
        </Alert>
      )}

      {state.phase === "result" && (
        <Alert
          variant={state.failures.length > 0 ? "destructive" : "default"}
          data-testid="bulk-result"
        >
          <AlertDescription className="flex flex-col items-start gap-2">
            <p>Approved {tracks(state.approved)}.</p>
            {state.failures.map((failure) => (
              <p key={failure.title}>{failure.title}: {failure.message}</p>
            ))}
            {state.stopped && <p>Stopped: the tracks after this one were not approved.</p>}
            <Button variant="outline" size="sm" onClick={dismiss}>Close</Button>
          </AlertDescription>
        </Alert>
      )}
    </div>
  );
}
