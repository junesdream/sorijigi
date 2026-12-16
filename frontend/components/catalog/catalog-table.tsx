import Link from "next/link";

import { Equalizer } from "@/components/equalizer";
import { Badge } from "@/components/ui/badge";
import { VerdictBadge } from "@/components/verdict-badge";
import type { components } from "@/lib/api-types";
import type { CatalogTrackData, CatalogViewData } from "@/lib/fetch-catalog";
import { formatCost } from "@/lib/format";
import { PLATFORM_LABELS, PLATFORM_ORDER, runStatusBadge } from "@/lib/labels";

type Platform = components["schemas"]["Platform"];
type Check = "license" | Platform;

const LINK_CLASS =
  "rounded underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";

// The license column first, then every platform chosen by at least one track (backend order).
function checkColumns(tracks: CatalogTrackData[]): Check[] {
  const used = new Set(tracks.flatMap((t) => t.target_platforms));
  return ["license", ...PLATFORM_ORDER.filter((p) => used.has(p))];
}

function VerdictCell({
  track, check, checking,
}: {
  track: CatalogTrackData;
  check: Check;
  checking: boolean;
}) {
  const verdict = track.verdicts?.find((v) => v.check === check);
  if (verdict) return <VerdictBadge verdict={verdict.verdict} />;
  if (check !== "license" && !track.target_platforms.includes(check)) {
    return (
      <span className="text-muted-foreground" title="Not selected for this track">
        –
      </span>
    );
  }
  if (check === "license" && track.ai_tool === "none") {
    return (
      <span className="text-muted-foreground" title="No license check runs for a track without an AI tool">
        No AI tool
      </span>
    );
  }
  return <span className="text-muted-foreground">{checking ? <Equalizer size="xs" /> : "Pending"}</span>;
}

function TrackRow({
  track, columns, checking,
}: {
  track: CatalogTrackData;
  columns: Check[];
  checking: boolean;
}) {
  const badge = checking ? { label: "Checking…", variant: "default" as const } : runStatusBadge(track.status);
  const started = track.status !== "created" || track.total_cost_usd > 0;
  return (
    <tr className="border-t align-top" data-testid="catalog-row">
      <td className="px-3 py-2">
        <div className="font-medium">{track.title}</div>
        <div className="text-muted-foreground">{track.artist}</div>
      </td>
      <td className="px-3 py-2">
        <Badge variant={badge.variant} data-testid="track-status">
          {checking && <Equalizer size="xs" />}
          {badge.label}
        </Badge>
      </td>
      {columns.map((check) => (
        <td key={check} className="px-3 py-2" data-check={check}>
          <VerdictCell track={track} check={check} checking={checking} />
        </td>
      ))}
      <td className="px-3 py-2 whitespace-nowrap">
        {started ? formatCost(track.total_cost_usd) : "–"}
        {started && !track.cost_complete && <span className="text-muted-foreground"> (incomplete)</span>}
      </td>
      <td className="px-3 py-2 whitespace-nowrap">
        <Link href={`/runs/${track.run_id}`} className={LINK_CLASS}>
          {track.status === "review_required" ? "Review" : "Open"}
        </Link>
      </td>
    </tr>
  );
}

// Overview of a catalog: one row per track, one verdict column per check.
export function CatalogTable({
  view, currentRunId,
}: {
  view: CatalogViewData;
  currentRunId: string | null;
}) {
  const columns = checkColumns(view.tracks);
  return (
    <div className="neon-box relative w-full overflow-x-auto rounded-lg" data-testid="catalog-table">
      <table className="w-full text-left text-sm">
        <thead className="bg-muted/50 text-muted-foreground">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">Track</th>
            <th scope="col" className="px-3 py-2 font-medium">Status</th>
            {columns.map((check) => (
              <th key={check} scope="col" className="px-3 py-2 font-medium">
                {check === "license" ? "AI tool license" : PLATFORM_LABELS[check]}
              </th>
            ))}
            <th scope="col" className="px-3 py-2 font-medium">Cost</th>
            <th scope="col" className="px-3 py-2 font-medium">
              <span className="sr-only">Run</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {view.tracks.map((track) => (
            <TrackRow
              key={track.run_id}
              track={track}
              columns={columns}
              checking={track.run_id === currentRunId}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}
