"use client";

import { useTranslations } from "next-intl";
import { useState, type ChangeEvent, type FormEvent } from "react";

import { AudioPlayer } from "@/components/audio/audio-player";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAudioProblemText, type AudioProblem } from "@/lib/audio-errors";
import { recallAudio } from "@/lib/audio-preview";
import { submitAudio, submitAudioCheck, submitAudioInfo } from "@/lib/submit-audio";
import type { AudioMode } from "@/lib/use-audio-mode";
import { Equalizer } from "@/components/equalizer";

const MAX_BYTES = 20 * 1024 * 1024; // only to save a round trip: the server decides

const SUBMIT = { full: submitAudio, light: submitAudioInfo, check: submitAudioCheck } as const;

// Optional: upload the track. Full mode: which licensed reference songs sound similar. Light
// mode: duration, format and tags (the track form uploads there too; this card is the retry).
// Check mode: starts the audio check job; the result card takes over when the run reloads. The
// track form starts it too: when that upload was refused, this card has its file and the reason.
export function AudioUploadCard({
  runId, mode, onAnalysed,
}: {
  runId: string;
  mode: Exclude<AudioMode, "off">;
  onAnalysed: () => Promise<void>;
}) {
  const t = useTranslations("audio.upload");
  const problemText = useAudioProblemText();
  const [remembered] = useState(() => (mode !== "full" ? recallAudio(runId) : undefined));
  const [file, setFile] = useState<File | null>(remembered?.file ?? null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<AudioProblem | null>(remembered?.problem ?? null);

  function pick(event: ChangeEvent<HTMLInputElement>) {
    const picked = event.target.files?.[0] ?? null;
    setFile(picked);
    setError(picked && picked.size > MAX_BYTES ? { code: "tooLarge" } : null);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file || file.size > MAX_BYTES) return;
    setError(null);
    setBusy(true);
    const result = await SUBMIT[mode](runId, file);
    if (result.kind === "done" || result.reload) await onAnalysed();
    if (result.kind === "error") {
      setError(result.problem);
      setBusy(false);
    }
  }

  return (
    <Card className="w-full" data-testid="audio-upload">
      <CardHeader>
        <CardTitle>{t(`${mode}.title`)}</CardTitle>
        <CardDescription>{t(`${mode}.description`)}</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="flex flex-col gap-4">
          {error && (
            <Alert variant="destructive">
              <AlertDescription>{problemText(error)}</AlertDescription>
            </Alert>
          )}
          <div className="flex flex-col gap-2">
            <Label htmlFor="audio-file">{t("fileLabel")}</Label>
            <Input
              id="audio-file"
              type="file"
              accept=".wav,.flac,.mp3"
              onChange={pick}
              disabled={busy}
            />
          </div>
          {mode === "light" && file && <AudioPlayer file={file} />}
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={!file || busy || file.size > MAX_BYTES}>
              {busy ? <><Equalizer size="xs" />{t(`${mode}.working`)}</> : t(`${mode}.action`)}
            </Button>
            <p aria-live="polite" className="text-base text-muted-foreground">
              {busy && t(`${mode}.busy`)}
            </p>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
