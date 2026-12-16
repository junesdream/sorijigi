"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { CopyButton } from "@/components/upload-pack/copy-button";
import { PlatformPackCard } from "@/components/upload-pack/platform-pack-card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { downloadText, packFilename } from "@/lib/download-text";
import { submitUploadPack, usePackProblemText, type UploadPack } from "@/lib/submit-upload-pack";
import { useLabels } from "@/lib/use-labels";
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
  const t = useTranslations("uploadPack.section");
  const problemText = usePackProblemText();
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
    setError(problemText(result.problem));
    if (result.reload) await onRefused();
  }

  return (
    <Card className="w-full" data-testid="upload-pack">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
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
              {busy ? <><Equalizer size="xs" />{t("preparing")}</> : t("prepare")}
            </Button>
            <p aria-live="polite" className="text-base text-muted-foreground">
              {busy && t("writing")}
            </p>
          </div>
        )}
        {pack && <PackView pack={pack} title={title} />}
      </CardContent>
    </Card>
  );
}

function PackView({ pack, title }: { pack: UploadPack; title: string }) {
  const t = useTranslations("uploadPack.section");
  const disclaimer = useTranslations("common")("disclaimer");
  const labels = useLabels();
  const platforms = pack.platforms ?? [];
  const skipped = pack.skipped ?? [];
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="outline" size="sm" onClick={() => downloadText(packFilename(title), pack.markdown)}>
          {t("download")}
        </Button>
        <CopyButton text={pack.markdown} label={t("copyAll")} />
      </div>
      <p className="text-base text-muted-foreground" data-testid="pack-what-now">
        {t("whatNow")}
      </p>
      {platforms.map((entry) => (
        <PlatformPackCard key={entry.platform} pack={entry} />
      ))}
      {skipped.length > 0 && (
        <Alert data-testid="pack-skipped">
          <AlertDescription>
            <p className="font-medium">{t("skippedTitle")}</p>
            <ul className="list-disc pl-5">
              {skipped.map((entry) => (
                <li key={entry.platform}>
                  {t("skippedItem", { platform: labels.platform(entry.platform), reason: entry.reason })}
                </li>
              ))}
            </ul>
          </AlertDescription>
        </Alert>
      )}
      {pack.removed_items > 0 && (
        <p className="text-base text-muted-foreground">
          {t("removed", { count: pack.removed_items })}
        </p>
      )}
      <p className="text-base font-medium">{disclaimer}</p>
    </div>
  );
}
