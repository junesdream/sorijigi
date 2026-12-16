"use client";

import { useTranslations } from "next-intl";

import { Equalizer } from "@/components/equalizer";
import { Badge } from "@/components/ui/badge";
import { VerdictBadge } from "@/components/verdict-badge";
import { Link } from "@/i18n/navigation";
import type { components } from "@/lib/api-types";
import type { CatalogTrackData, CatalogViewData } from "@/lib/fetch-catalog";
import { formatCost } from "@/lib/format";
import { PLATFORM_ORDER } from "@/lib/labels";
import { useLabels } from "@/lib/use-labels";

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
  const t = useTranslations("catalog.table");
  const verdict = track.verdicts?.find((v) => v.check === check);
  if (verdict) return <VerdictBadge verdict={verdict.verdict} />;
  if (check !== "license" && !track.target_platforms.includes(check)) {
    return (
      <span className="text-muted-foreground" title={t("notSelected")}>
        –
      </span>
    );
  }
  if (check === "license" && track.ai_tool === "none") {
    return (
      <span className="text-muted-foreground" title={t("noLicenseCheck")}>
        {t("noAiTool")}
      </span>
    );
  }
  return <span className="text-muted-foreground">{checking ? <Equalizer size="xs" /> : t("pending")}</span>;
}

function TrackRow({
  track, columns, checking,
}: {
  track: CatalogTrackData;
  columns: Check[];
  checking: boolean;
}) {
  const t = useTranslations("catalog.table");
  const labels = useLabels();
  const badge = checking
    ? { label: t("checking"), variant: "default" as const }
    : labels.runStatus(track.status);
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
        {started && !track.cost_complete && <span className="text-muted-foreground"> {t("incomplete")}</span>}
      </td>
      <td className="px-3 py-2 whitespace-nowrap">
        <Link href={`/runs/${track.run_id}`} className={LINK_CLASS}>
          {track.status === "review_required" ? t("review") : t("open")}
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
  const t = useTranslations("catalog.table");
  const labels = useLabels();
  const columns = checkColumns(view.tracks);
  return (
    <div className="neon-box relative w-full overflow-x-auto rounded-lg" data-testid="catalog-table">
      <table className="w-full text-left text-sm">
        <thead className="bg-muted/50 text-muted-foreground">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">{t("track")}</th>
            <th scope="col" className="px-3 py-2 font-medium">{t("status")}</th>
            {columns.map((check) => (
              <th key={check} scope="col" className="px-3 py-2 font-medium">
                {check === "license" ? t("aiToolLicense") : labels.platform(check)}
              </th>
            ))}
            <th scope="col" className="px-3 py-2 font-medium">{t("cost")}</th>
            <th scope="col" className="px-3 py-2 font-medium">
              <span className="sr-only">{t("run")}</span>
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
