"use client";

import { useTranslations } from "next-intl";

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
  const t = useTranslations("run.controls");
  return (
    <div className="flex w-full items-center justify-between gap-4">
      <div className="flex flex-col gap-1">
      <p className="text-base" data-testid="total-cost">
        {t.rich("totalCost", {
          amount: formatCost(cost.usd),
          cost: (chunks) => <span className="font-medium">{chunks}</span>,
        })}
        {!cost.complete && <span className="text-muted-foreground"> {t("incomplete")}</span>}
      </p>
      <p className="text-base text-muted-foreground">{t("costHint")}</p>
      </div>
      <div className="flex gap-2">
        {streaming && (
          <Button variant="outline" onClick={onStop}>
            {t("stop")}
          </Button>
        )}
        {canResume && <Button onClick={onResume}>{t("resume")}</Button>}
      </div>
    </div>
  );
}
