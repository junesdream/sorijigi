"use client";

import { useTranslations } from "next-intl";

import { Badge } from "@/components/ui/badge";
import { VerdictBadge } from "@/components/verdict-badge";
import type { RunSummaryData } from "@/lib/fetch-run-history";
import { formatCost, formatTimestamp } from "@/lib/format";
import { Link } from "@/i18n/navigation";
import { useLabels } from "@/lib/use-labels";

const LINK_CLASS =
  "rounded underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";

function Verdicts({ run }: { run: RunSummaryData }) {
  const labels = useLabels();
  const verdicts = run.verdicts ?? [];
  if (verdicts.length === 0) return <span className="text-muted-foreground">–</span>;
  return (
    <ul className="flex flex-col gap-1 sm:min-w-56">
      {verdicts.map((v) => (
        <li
          key={v.check}
          className="flex flex-wrap items-center justify-between gap-x-3 gap-y-0.5"
          data-check={v.check}
        >
          <span className="text-sm text-muted-foreground">{labels.check(v.check)}</span>
          <VerdictBadge verdict={v.verdict} />
        </li>
      ))}
    </ul>
  );
}

// The status and the re-check mark. Shown in its own column from `sm` up, and inside the track
// cell below it (a phone has no room for six columns); only the first copy carries test ids.
function StatusBadges({ run, testIds }: { run: RunSummaryData; testIds: boolean }) {
  const t = useTranslations("history.table");
  const status = useLabels().runStatus(run.status);
  return (
    <div className="flex flex-col items-start gap-1">
      <Badge variant={status.variant} data-testid={testIds ? "run-status" : undefined}>
        {status.label}
      </Badge>
      {run.needs_recheck && (
        <Badge
          variant="outline"
          className="border-neon-yellow/60 bg-neon-yellow/15 text-neon-yellow"
          title={t("recheckTitle")}
          data-testid={testIds ? "recheck-badge" : undefined}
        >
          {t("needsRecheck")}
        </Badge>
      )}
    </div>
  );
}

const isStarted = (run: RunSummaryData) => run.status !== "created" || run.total_cost_usd > 0;

function Cost({ run }: { run: RunSummaryData }) {
  const t = useTranslations("history.table");
  const started = isStarted(run);
  return (
    <>
      {started ? formatCost(run.total_cost_usd) : "–"}
      {started && !run.cost_complete && <span className="text-muted-foreground"> {t("incomplete")}</span>}
    </>
  );
}

function HistoryRow({ run }: { run: RunSummaryData }) {
  const t = useTranslations("history.table");
  return (
    <tr className="border-t align-top" data-testid="history-row">
      <td className="px-3 py-2">
        <div className="font-medium">{run.title}</div>
        <div className="text-muted-foreground">{run.artist}</div>
        {run.catalog_id && (
          <Link
            href={`/catalog?id=${run.catalog_id}`}
            className={`${LINK_CLASS} text-sm text-muted-foreground`}
          >
            {t("fromCatalog")}
          </Link>
        )}
        <div className="mt-2 flex flex-col gap-1 text-sm sm:hidden">
          <StatusBadges run={run} testIds={false} />
          <span className="text-muted-foreground">
            {isStarted(run) && <><Cost run={run} /> · </>}
            {formatTimestamp(run.created_at)}
          </span>
        </div>
      </td>
      <td className="hidden px-3 py-2 sm:table-cell">
        <StatusBadges run={run} testIds />
      </td>
      <td className="px-3 py-2">
        <Verdicts run={run} />
      </td>
      <td className="hidden px-3 py-2 whitespace-nowrap sm:table-cell">
        <Cost run={run} />
      </td>
      <td className="hidden px-3 py-2 whitespace-nowrap text-muted-foreground sm:table-cell">
        {formatTimestamp(run.created_at)}
      </td>
      <td className="px-3 py-2 whitespace-nowrap">
        <Link href={`/runs/${run.run_id}`} className={LINK_CLASS}>
          {run.status === "review_required" ? t("review") : t("open")}
          <span className="sr-only"> {run.title}</span>
        </Link>
      </td>
    </tr>
  );
}

// One row per run, newest first: the verdict of every check, the cost and a link to the run.
export function HistoryTable({ runs }: { runs: RunSummaryData[] }) {
  const t = useTranslations("history.table");
  return (
    <div className="neon-box relative w-full overflow-x-auto rounded-lg" data-testid="history-table">
      <table className="w-full text-left text-sm">
        <thead className="bg-muted/50 text-muted-foreground">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">{t("track")}</th>
            <th scope="col" className="hidden px-3 py-2 font-medium sm:table-cell">{t("status")}</th>
            <th scope="col" className="px-3 py-2 font-medium">{t("verdicts")}</th>
            <th scope="col" className="hidden px-3 py-2 font-medium sm:table-cell">{t("cost")}</th>
            <th scope="col" className="hidden px-3 py-2 font-medium sm:table-cell">{t("created")}</th>
            <th scope="col" className="px-3 py-2 font-medium">
              <span className="sr-only">{t("run")}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <HistoryRow key={run.run_id} run={run} />
          ))}
        </tbody>
      </table>
    </div>
  );
}
