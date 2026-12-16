"use client";

import { useTranslations } from "next-intl";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import {
  AXIS_TICK, BAR_GAP, ChartCard, ChartTooltip, DataTable, GRID_STROKE, MAX_BAR,
} from "@/components/report/charts/chart-parts";
import type { CheckMetrics } from "@/lib/check-metrics";
import { formatCost, formatDuration } from "@/lib/format";

type Measure = "seconds" | "costUsd";

// One measure per chart (two scales never share an axis): time and cost per check. A check
// without usage has no bar and shows "n/a" in the tooltip and the table.
function UsageChart({
  metrics, measure, title, description, series, ariaLabel, tone, format, tickFormat, testId,
}: {
  metrics: CheckMetrics[];
  measure: Measure;
  title: string;
  description: string;
  series: string;
  ariaLabel: string;
  tone: "time" | "cost";
  format: (value: number | null) => string;
  tickFormat: (value: number) => string;
  testId: string;
}) {
  const t = useTranslations("report.charts");
  return (
    <ChartCard
      testId={testId}
      title={title}
      description={description}
      chart={
        <div role="img" aria-label={ariaLabel}>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={metrics} margin={{ top: 8, right: 4, left: 0, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke={GRID_STROKE} />
              <XAxis
                dataKey="shortName" interval={0} angle={-35} textAnchor="end" height={72}
                tick={AXIS_TICK} tickLine={false} axisLine={{ stroke: GRID_STROKE }}
              />
              <YAxis
                tick={AXIS_TICK} tickLine={false} axisLine={false} width={68}
                tickFormatter={tickFormat}
              />
              <Tooltip
                cursor={{ fill: "color-mix(in oklch, var(--muted-foreground) 12%, transparent)" }}
                content={({ active, payload }) => {
                  const row = payload?.[0]?.payload as CheckMetrics | undefined;
                  return (
                    <ChartTooltip
                      active={active}
                      row={row && {
                        name: row.name,
                        entries: [{ label: series, value: format(row[measure]), color: `var(--chart-${tone})` }],
                      }}
                    />
                  );
                }}
              />
              <Bar
                dataKey={measure} name={series} fill={`var(--chart-${tone})`} className={`bar-${tone}`}
                maxBarSize={MAX_BAR} radius={[4, 4, 0, 0]} {...BAR_GAP}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      }
      table={
        <DataTable
          headers={[t("check"), series]}
          rows={metrics.map((m) => [m.name, format(m[measure]) || t("na")])}
        />
      }
    />
  );
}

export function UsageCharts({ metrics }: { metrics: CheckMetrics[] }) {
  const t = useTranslations("report.charts");
  // The API sends a duration for every finished check; none at all means no usage is known.
  if (metrics.every((m) => m.seconds == null && m.costUsd == null)) return null;
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <UsageChart
        metrics={metrics} measure="seconds" title={t("timeTitle")} series={t("timeSeries")}
        description={t("timeDescription")} ariaLabel={t("timeAria")} tone="time"
        format={(v) => formatDuration(v) || t("na")}
        tickFormat={(v) => `${v} s`} testId="time"
      />
      <UsageChart
        metrics={metrics} measure="costUsd" title={t("costTitle")} series={t("costSeries")}
        description={t("costDescription")} ariaLabel={t("costAria")} tone="cost"
        format={(v) => (v == null ? t("na") : formatCost(v))} tickFormat={formatCost} testId="cost"
      />
    </div>
  );
}
