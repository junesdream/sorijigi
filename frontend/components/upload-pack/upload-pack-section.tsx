"use client";

import { useState } from "react";

import { CopyButton } from "@/components/upload-pack/copy-button";
import { PlatformPackCard } from "@/components/upload-pack/platform-pack-card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { downloadText, packFilename } from "@/lib/download-text";
import { PLATFORM_LABELS } from "@/lib/labels";
import { submitUploadPack, type UploadPack } from "@/lib/submit-upload-pack";
import { Equalizer } from "@/components/equalizer";

// After a human approved the report: disclosure text and an upload checklist for each platform
// the user chose. On demand (it asks the model once; the backend stores the result).
export function UploadPackSection({
  runId, title, onRefused,
}: {
  runId: string;
  title: string;
  onRefused: () => Promise<void>; // the run is not what this page shows: reload it
}) {
  const [pack, setPack] = useState<UploadPack | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function generate() {
    setError(null);
    setBusy(true);
    const result = await submitUploadPack(runId);
    setBusy(false);
    if (result.kind === "done") {
      setPack(result.pack);
      return;
    }
    setError(result.message);
    if (result.reload) await onRefused();
  }

  return (
    <Card className="w-full" data-testid="upload-pack">
      <CardHeader>
        <CardTitle>Upload pack</CardTitle>
        <CardDescription>
          A disclosure text and a checklist for each platform you chose, written from the approved
          report only. Checklist items are entries of the report, copied word for word, and name
          the check they come from. Informational only, not legal advice.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {error && (
          <Alert variant="destructive">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}
        {!pack && (
          <div className="flex flex-wrap items-center gap-3">
            <Button onClick={generate} disabled={busy}>
              {busy ? <><Equalizer size="xs" />Preparing…</> : "Prepare upload pack"}
            </Button>
            <p aria-live="polite" className="text-base text-muted-foreground">
              {busy && "Writing the pack from the report… this can take a few seconds."}
            </p>
          </div>
        )}
        {pack && <PackView pack={pack} title={title} />}
      </CardContent>
    </Card>
  );
}

function PackView({ pack, title }: { pack: UploadPack; title: string }) {
  const platforms = pack.platforms ?? [];
  const skipped = pack.skipped ?? [];
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="outline" size="sm" onClick={() => downloadText(packFilename(title), pack.markdown)}>
          Download .md
        </Button>
        <CopyButton text={pack.markdown} label="Copy all as Markdown" />
      </div>
      <p className="text-base text-muted-foreground" data-testid="pack-what-now">
        What now: use each text when you upload to that platform, and go through its checklist.
      </p>
      {platforms.map((entry) => (
        <PlatformPackCard key={entry.platform} pack={entry} />
      ))}
      {skipped.length > 0 && (
        <Alert data-testid="pack-skipped">
          <AlertDescription>
            <p className="font-medium">Not included</p>
            <ul className="list-disc pl-5">
              {skipped.map((entry) => (
                <li key={entry.platform}>
                  {PLATFORM_LABELS[entry.platform]}: {entry.reason}
                </li>
              ))}
            </ul>
          </AlertDescription>
        </Alert>
      )}
      {pack.removed_items > 0 && (
        <p className="text-base text-muted-foreground">
          {pack.removed_items === 1
            ? "1 cited item was left out because its source is not in the report."
            : `${pack.removed_items} cited items were left out because their source is not in the report.`}
        </p>
      )}
      <p className="text-base font-medium">{pack.disclaimer}</p>
    </div>
  );
}
