"use client";

import { useTranslations } from "next-intl";

import { HistoryTable } from "@/components/history/history-table";
import { Loading } from "@/components/equalizer";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import type { RunStatusValue } from "@/lib/fetch-run-history";
import { RUN_STATUS_ORDER } from "@/lib/labels";
import { useLabels } from "@/lib/use-labels";
import { PAGE_SIZE, useRunHistory } from "@/lib/use-run-history";

const ALL = "all";

// The history page: the signed-in user's runs, newest first, with a status filter. The API only
// ever lists the runs of the person who asks (docs/design/security.md).
export function HistoryScreen() {
  const t = useTranslations("history.screen");
  const labels = useLabels();
  const history = useRunHistory();
  const { page, offset, status } = history;
  const total = page?.total ?? 0;
  const first = total === 0 ? 0 : offset + 1;
  const last = Math.min(offset + PAGE_SIZE, total);
  const p = useTranslations("history.problem");
  const problemText = !history.problem
    ? null
    : history.problem.code === "loadFailed"
      ? p("loadFailed", { status: history.problem.status })
      : p(history.problem.code);

  return (
    <div className="flex w-full flex-col gap-6">
      <p className="text-backdrop w-fit max-w-full px-3 py-1 text-base text-muted-foreground" data-testid="history-note">
        {t("note")}
      </p>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-2">
          <Label htmlFor="status-filter">{t("status")}</Label>
          <Select
            value={status ?? ALL}
            onValueChange={(value) => history.setStatus(value === ALL ? null : (value as RunStatusValue))}
          >
            <SelectTrigger id="status-filter" className="w-56">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>{t("allRuns")}</SelectItem>
              {RUN_STATUS_ORDER.map((s) => (
                <SelectItem key={s} value={s}>
                  {labels.runStatus(s).label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <p className="text-base text-muted-foreground" data-testid="history-count">
          {page ? t("count", { first, last, total }) : ""}
        </p>
      </div>

      {history.problem && (
        <Alert variant="destructive" className="w-full">
          <AlertDescription className="flex flex-col items-start gap-3">
            <p>{problemText}</p>
            <Button variant="outline" size="sm" onClick={history.reload}>
              {t("retry")}
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {!page ? (
        !history.problem && <Loading />
      ) : page.runs.length === 0 ? (
        <p className="text-base text-muted-foreground" data-testid="history-empty">
          {status ? t("emptyFiltered") : t("empty")}
        </p>
      ) : (
        <div className={history.loading ? "opacity-60" : undefined} aria-busy={history.loading}>
          <HistoryTable runs={page.runs} />
        </div>
      )}

      {page && total > PAGE_SIZE && (
        <div className="flex items-center justify-between gap-3">
          <Button
            variant="outline"
            disabled={offset === 0 || history.loading}
            onClick={() => history.setOffset(Math.max(0, offset - PAGE_SIZE))}
          >
            {t("newer")}
          </Button>
          <Button
            variant="outline"
            disabled={offset + PAGE_SIZE >= total || history.loading}
            onClick={() => history.setOffset(offset + PAGE_SIZE)}
          >
            {t("older")}
          </Button>
        </div>
      )}
    </div>
  );
}
