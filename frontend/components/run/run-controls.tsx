import { Button } from "@/components/ui/button";
import { formatCost } from "@/lib/format";

export function RunControls({
  streaming, canResume, cost, onStop, onResume,
}: {
  streaming: boolean;
  canResume: boolean;
  cost: { usd: number; complete: boolean };
  onStop: () => void;
  onResume: () => void;
}) {
  return (
    <div className="flex w-full items-center justify-between gap-4">
      <div className="flex flex-col gap-1">
      <p className="text-base" data-testid="total-cost">
        Total cost: <span className="font-medium">{formatCost(cost.usd)}</span>
        {!cost.complete && <span className="text-muted-foreground"> (incomplete)</span>}
      </p>
      <p className="text-base text-muted-foreground">What the AI answers for this check cost.</p>
      </div>
      <div className="flex gap-2">
        {streaming && (
          <Button variant="outline" onClick={onStop}>
            Stop
          </Button>
        )}
        {canResume && <Button onClick={onResume}>Resume</Button>}
      </div>
    </div>
  );
}
