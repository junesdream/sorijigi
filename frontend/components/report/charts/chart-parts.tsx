"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import "@/components/report/charts/neon-chart.css";

// Axis text and hairline grid: recessive, in text tokens (never the series colour).
export const AXIS_TICK = { fill: "var(--muted-foreground)", fontSize: 14 };
export const GRID_STROKE = "color-mix(in oklch, var(--muted-foreground) 25%, transparent)";
export const BAR_GAP = { stroke: "var(--card)", strokeWidth: 2 }; // 2px surface gap
export const MAX_BAR = 24;

type Row = { name: string; entries: { label: string; value: string; color: string }[] };

// Hover readout of one bar: values lead, names follow, a short line keys the series.
export function ChartTooltip({ active, row }: { active?: boolean; row?: Row | null }) {
  if (!active || !row) return null;
  return (
    <div className="rounded-md border border-border bg-popover px-3 py-2 text-sm shadow-lg">
      <p className="mb-1 font-medium">{row.name}</p>
      {row.entries.map((entry) => (
        <p key={entry.label} className="flex items-center gap-2">
          <span className="h-0.5 w-3" style={{ background: entry.color }} aria-hidden />
          <span className="font-semibold">{entry.value}</span>
          <span className="text-muted-foreground">{entry.label}</span>
        </p>
      ))}
    </div>
  );
}

// A chart with its title, and the same numbers as a table (a chart is never the only way in).
export function ChartCard({
  title,
  description,
  chart,
  table,
  testId,
}: {
  title: string;
  description: string;
  chart: ReactNode;
  table: ReactNode;
  testId: string;
}) {
  const t = useTranslations("report.charts");
  return (
    <figure className="neon-box neon-chart flex min-w-0 flex-col gap-2 rounded-lg p-4" data-chart={testId}>
      <figcaption>
        <p className="font-medium">{title}</p>
        <p className="text-base text-muted-foreground">{description}</p>
      </figcaption>
      {chart}
      <details className="text-base">
        <summary className="cursor-pointer rounded text-neon-cyan focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
          {t("showTable")}
        </summary>
        <div className="mt-2 overflow-x-auto">{table}</div>
      </details>
    </figure>
  );
}

export function DataTable({ headers, rows }: { headers: string[]; rows: string[][] }) {
  return (
    <table className="w-full text-left text-sm">
      <thead>
        <tr className="text-muted-foreground">
          {headers.map((header) => (
            <th key={header} className="py-1 pr-3 font-medium">
              {header}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row[0]} className="border-t border-border/50">
            {row.map((cell, i) => (
              <td key={i} className="py-1 pr-3">
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
