import { Badge } from "@/components/ui/badge";
import type { SnapshotCheckData } from "@/lib/fetch-policy-check";
import { SNAPSHOT_STATUS_BADGES } from "@/lib/labels";
import { safeHttpUrl } from "@/lib/safe-url";

const LINK_CLASS =
  "rounded underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";

function Relevance({ snapshot }: { snapshot: SnapshotCheckData }) {
  const { assessment, review } = snapshot;
  if (!assessment) return <span className="text-muted-foreground">–</span>;
  if (!assessment.relevant) return <span className="text-muted-foreground">Not relevant</span>;
  return (
    <div className="flex flex-col items-start gap-1">
      <Badge variant="destructive">Relevant</Badge>
      <span className="text-sm text-muted-foreground" data-testid="review-state">
        {review ? (review.decision === "accept" ? "Accepted" : "Dismissed") : "Needs review"}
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
  const badge = SNAPSHOT_STATUS_BADGES[snapshot.status];
  const url = snapshot.url ? safeHttpUrl(snapshot.url) : null;
  const share = snapshot.found_share;
  return (
    <tr className="border-t align-top" data-testid="snapshot-row" data-file={snapshot.file}>
      <td className="px-3 py-2">
        <div className="font-medium">{snapshot.title ?? snapshot.file}</div>
        <div className="text-muted-foreground">
          {snapshot.source ? `${snapshot.source} · ` : ""}
          {snapshot.as_of ? `snapshot ${snapshot.as_of}` : snapshot.file}
        </div>
      </td>
      <td className="px-3 py-2">
        <Badge variant={badge.variant} data-testid="snapshot-status">{badge.label}</Badge>
        {snapshot.assessment_reused && (
          <div className="mt-1 text-sm text-muted-foreground">Same as last check</div>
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
            Open page<span className="sr-only"> of {snapshot.title ?? snapshot.file}</span>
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
  return (
    <div className="neon-box relative w-full overflow-x-auto rounded-lg" data-testid="snapshot-table">
      <table className="w-full text-left text-sm">
        <thead className="bg-muted/50 text-muted-foreground">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">Policy</th>
            <th scope="col" className="px-3 py-2 font-medium">Status</th>
            <th scope="col" className="px-3 py-2 font-medium" title="Share of the snapshot text found on the live page">
              Found
            </th>
            <th scope="col" className="px-3 py-2 font-medium">Relevance</th>
            <th scope="col" className="px-3 py-2 font-medium">Detail</th>
            <th scope="col" className="px-3 py-2 font-medium">
              <span className="sr-only">Live page</span>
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
