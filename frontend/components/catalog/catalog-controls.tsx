import { Equalizer } from "@/components/equalizer";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import type { CatalogViewData } from "@/lib/fetch-catalog";
import { formatCost } from "@/lib/format";

const STARTABLE = new Set(["created", "interrupted"]);

// Total cost against the shared budget, and the queue buttons. The tracks are checked one after
// another; each stops at its human review, which is done afterwards on the track's page.
export function CatalogControls({
  view, running, note, onRun, onStop, onNew,
}: {
  view: CatalogViewData;
  running: boolean;
  note: string | null;
  onRun: () => void;
  onStop: () => void;
  onNew: () => void;
}) {
  const queued = view.tracks.filter((t) => STARTABLE.has(t.status)).length;
  const untouched = view.tracks.every((t) => t.status === "created");
  const waiting = view.tracks.filter((t) => t.status === "review_required").length;
  return (
    <div className="flex w-full flex-col gap-4">
      <div className="flex w-full flex-wrap items-center justify-between gap-4">
        <div className="flex flex-col gap-1 text-base">
          <p data-testid="catalog-cost">
            Total cost: <span className="font-medium">{formatCost(view.total_cost_usd)}</span> of{" "}
            {formatCost(view.budget_usd)} budget
            {!view.cost_complete && <span className="text-muted-foreground"> (incomplete)</span>}
          </p>
          <p className="text-base text-muted-foreground">
            Cost is what the AI answers cost. The budget is the most this catalog may spend: when it
            is used up, the remaining tracks are not checked.
          </p>
          <p className="text-muted-foreground" data-testid="catalog-counts">
            {view.tracks.length} tracks · {queued} to check · {waiting} waiting for review
          </p>
        </div>
        <div className="flex gap-2">
          {running ? (
            <Button variant="outline" onClick={onStop}>
              Stop
            </Button>
          ) : (
            <>
              <Button variant="outline" onClick={onNew}>
                New catalog
              </Button>
              {queued > 0 && (
                <Button onClick={onRun}>
                  Check {untouched ? "all" : "remaining"} {queued} track
                  {queued === 1 ? "" : "s"}
                </Button>
              )}
            </>
          )}
        </div>
      </div>
      {running && (
        <Alert>
          <AlertDescription className="flex items-center gap-3">
            <Equalizer size="md" tone="neon" />
            Checking the tracks one after another. You can leave this page open; Stop keeps the
            finished checks.
          </AlertDescription>
        </Alert>
      )}
      {note && (
        <Alert variant="destructive" data-testid="catalog-note">
          <AlertDescription>{note}</AlertDescription>
        </Alert>
      )}
    </div>
  );
}
