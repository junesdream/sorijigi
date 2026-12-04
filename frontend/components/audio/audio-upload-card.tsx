"use client";

import { useState, type ChangeEvent, type FormEvent } from "react";

import { AudioPlayer } from "@/components/audio/audio-player";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { recallAudio } from "@/lib/audio-preview";
import { submitAudio, submitAudioInfo } from "@/lib/submit-audio";
import type { AudioMode } from "@/lib/use-audio-mode";
import { Equalizer } from "@/components/equalizer";

const MAX_BYTES = 20 * 1024 * 1024; // only to save a round trip: the server decides

const TEXT = {
  full: {
    title: "Compare with licensed songs (optional)",
    description:
      "Upload the track (WAV, FLAC or MP3, up to 20 MB) to see which licensed reference songs " +
      "sound similar. This is only a hint for the reviewer. The audio is analysed in memory and " +
      "not stored.",
    action: "Analyse audio",
    working: "Analysing…",
    busy: "Analysing audio… (first upload can take ~5 s)",
  },
  light: {
    title: "Add the audio file (optional)",
    description:
      "Upload the track (WAV, FLAC or MP3, up to 20 MB) to see its length, format and tags in " +
      "the report and to play it here. The file is read in memory and not stored. It is not " +
      "compared with other songs: that needs full mode.",
    action: "Read audio",
    working: "Reading…",
    busy: "Reading audio…",
  },
} as const;

// Optional: upload the track. Full mode: which licensed reference songs sound similar. Light
// mode: duration, format and tags (the track form uploads there too; this card is the retry).
export function AudioUploadCard({
  runId, mode, onAnalysed,
}: {
  runId: string;
  mode: Exclude<AudioMode, "off">;
  onAnalysed: () => Promise<void>;
}) {
  const text = TEXT[mode];
  const [remembered] = useState(() => (mode === "light" ? recallAudio(runId) : undefined));
  const [file, setFile] = useState<File | null>(remembered?.file ?? null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(remembered?.error ?? null);

  function pick(event: ChangeEvent<HTMLInputElement>) {
    const picked = event.target.files?.[0] ?? null;
    setFile(picked);
    setError(picked && picked.size > MAX_BYTES ? "The file is too large. The limit is 20 MB." : null);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file || file.size > MAX_BYTES) return;
    setError(null);
    setBusy(true);
    const result = await (mode === "light" ? submitAudioInfo : submitAudio)(runId, file);
    if (result.kind === "done" || result.reload) await onAnalysed();
    if (result.kind === "error") {
      setError(result.message);
      setBusy(false);
    }
  }

  return (
    <Card className="w-full" data-testid="audio-upload">
      <CardHeader>
        <CardTitle>{text.title}</CardTitle>
        <CardDescription>{text.description}</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="flex flex-col gap-4">
          {error && (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}
          <div className="flex flex-col gap-2">
            <Label htmlFor="audio-file">Audio file</Label>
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
              {busy ? <><Equalizer size="xs" />{text.working}</> : text.action}
            </Button>
            <p aria-live="polite" className="text-sm text-muted-foreground">
              {busy && text.busy}
            </p>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
