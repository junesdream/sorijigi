"use client";

import { useTranslations } from "next-intl";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import {
  AXIS_TICK, BAR_GAP, ChartCard, ChartTooltip, DataTable, GRID_STROKE, MAX_BAR,
} from "@/components/report/charts/chart-parts";
import type { CheckMetrics } from "@/lib/check-metrics";

// To-dos per check: required actions and monetization conditions, stacked.
export function TodoChart({ metrics }: { metrics: CheckMetrics[] }) {
  const t = useTranslations("report.charts");
  const ACTIONS = t("actions");
  const CONDITIONS = t("conditions");
  return (
    <ChartCard
      testId="todos"
      title={t("todoTitle")}
      description={t("todoDescription")}
      chart={
        <div role="img" aria-label={t("todoAria")}>
          <ResponsiveContainer width="100%" height={250}>
            <BarChart data={metrics} margin={{ top: 8, right: 4, left: -16, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke={GRID_STROKE} />
              <XAxis
                dataKey="shortName" interval={0} angle={-35} textAnchor="end" height={72}
                tick={AXIS_TICK} tickLine={false} axisLine={{ stroke: GRID_STROKE }}
              />
              <YAxis allowDecimals={false} tick={AXIS_TICK} tickLine={false} axisLine={false} />
              <Tooltip
                cursor={{ fill: "color-mix(in oklch, var(--muted-foreground) 12%, transparent)" }}
                content={({ active, payload }) => {
                  const row = payload?.[0]?.payload as CheckMetrics | undefined;
                  return (
                    <ChartTooltip
                      active={active}
                      row={row && {
                        name: row.name,
                        entries: [
                          { label: ACTIONS, value: String(row.actions), color: "var(--chart-actions)" },
                          { label: CONDITIONS, value: String(row.conditions), color: "var(--chart-conditions)" },
                        ],
                      }}
                    />
                  );
                }}
              />
              <Legend
                verticalAlign="bottom"
                wrapperStyle={{ fontSize: 14, color: "var(--foreground)" }}
                formatter={(value) => <span className="text-foreground">{value}</span>}
              />
              <Bar
                dataKey="actions" name={ACTIONS} stackId="todo" fill="var(--chart-actions)"
                className="bar-actions" maxBarSize={MAX_BAR} {...BAR_GAP}
              />
              <Bar
                dataKey="conditions" name={CONDITIONS} stackId="todo" fill="var(--chart-conditions)"
                className="bar-conditions" maxBarSize={MAX_BAR} radius={[4, 4, 0, 0]} {...BAR_GAP}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      }
      table={
        <DataTable
          headers={[t("check"), ACTIONS, CONDITIONS]}
          rows={metrics.map((m) => [m.name, String(m.actions), String(m.conditions)])}
        />
      }
    />
  );
}
