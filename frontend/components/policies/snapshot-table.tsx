import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import type { SnapshotCheckData } from "@/lib/fetch-policy-check";
import { useLabels } from "@/lib/use-labels";
import { safeHttpUrl } from "@/lib/safe-url";

const LINK_CLASS =
  "rounded underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";

const sr = (chunks: ReactNode) => <span className="sr-only">{chunks}</span>;

function Relevance({ snapshot }: { snapshot: SnapshotCheckData }) {
  const t = useTranslations("policies.table");
  const { assessment, review } = snapshot;
  if (!assessment) return <span className="text-muted-foreground">–</span>;
  if (!assessment.relevant) return <span className="text-muted-foreground">{t("notRelevant")}</span>;
  return (
    <div className="flex flex-col items-start gap-1">
      <Badge variant="destructive">{t("relevant")}</Badge>
      <span className="text-sm text-muted-foreground" data-testid="review-state">
        {review
          ? t(review.decision === "accept" ? "accepted" : "dismissed")
          : t("needsReview")}
      </span>
    </div>
  );
}

// What explains the status: the model's summary of a change, or the note of the watcher.
function Detail({ snapshot }: { snapshot: SnapshotCheckData }) {
  const text = snapshot.assessment?.summary ?? snapshot.note;
  return text ? <span>{text}</span> : <span className="text-muted-foreground">–</span>;
}

function SnapshotRow({ snapshot }: { snapshot: SnapshotCheckData }) {
  const t = useTranslations("policies.table");
  const labels = useLabels();
  const badge = labels.snapshotStatus(snapshot.status);
  const url = snapshot.url ? safeHttpUrl(snapshot.url) : null;
  const share = snapshot.found_share;
  return (
    <tr className="border-t align-top" data-testid="snapshot-row" data-file={snapshot.file}>
      <td className="px-3 py-2">
        <div className="font-medium">{snapshot.title ?? snapshot.file}</div>
        <div className="text-muted-foreground">
          {snapshot.source ? `${snapshot.source} · ` : ""}
          {snapshot.as_of ? t("snapshotDate", { date: snapshot.as_of }) : snapshot.file}
        </div>
      </td>
      <td className="px-3 py-2">
        <Badge variant={badge.variant} data-testid="snapshot-status">{badge.label}</Badge>
        {snapshot.assessment_reused && (
          <div className="mt-1 text-sm text-muted-foreground">{t("sameAsLast")}</div>
        )}
      </td>
      <td className="px-3 py-2 whitespace-nowrap">
        {share == null ? "–" : `${Math.round(share * 100)}%`}
      </td>
      <td className="px-3 py-2"><Relevance snapshot={snapshot} /></td>
      <td className="px-3 py-2 max-w-xs"><Detail snapshot={snapshot} /></td>
      <td className="px-3 py-2 whitespace-nowrap">
        {url ? (
          <a href={url} target="_blank" rel="noopener noreferrer" className={LINK_CLASS}>
            {t.rich("openPage", { title: snapshot.title ?? snapshot.file, sr })}
          </a>
        ) : (
          "–"
        )}
      </td>
    </tr>
  );
}

// One row per policy snapshot, as the watcher reported it.
export function SnapshotTable({ snapshots }: { snapshots: SnapshotCheckData[] }) {
  const t = useTranslations("policies.table");
  return (
    <div className="neon-box relative w-full overflow-x-auto rounded-lg" data-testid="snapshot-table">
      <table className="w-full text-left text-sm">
        <thead className="bg-muted/50 text-muted-foreground">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">{t("policy")}</th>
            <th scope="col" className="px-3 py-2 font-medium">{t("status")}</th>
            <th scope="col" className="px-3 py-2 font-medium" title={t("foundTitle")}>
              {t("found")}
            </th>
            <th scope="col" className="px-3 py-2 font-medium">{t("relevance")}</th>
            <th scope="col" className="px-3 py-2 font-medium">{t("detail")}</th>
            <th scope="col" className="px-3 py-2 font-medium">
              <span className="sr-only">{t("livePage")}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {snapshots.map((snapshot) => (
            <SnapshotRow key={snapshot.file} snapshot={snapshot} />
          ))}
        </tbody>
      </table>
    </div>
  );
}
