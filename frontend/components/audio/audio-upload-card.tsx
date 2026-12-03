"use client";

import { useState, type ChangeEvent, type FormEvent } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { submitAudio } from "@/lib/submit-audio";
import { Equalizer } from "@/components/equalizer";

const MAX_BYTES = 20 * 1024 * 1024; // only to save a round trip: the server decides

// Optional: upload the track to see which licensed reference songs sound similar.
export function AudioUploadCard({
  runId, onAnalysed,
}: {
  runId: string;
  onAnalysed: () => Promise<void>;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
    const result = await submitAudio(runId, file);
    if (result.kind === "done" || result.reload) await onAnalysed();
    if (result.kind === "error") {
      setError(result.message);
      setBusy(false);
    }
  }

  return (
    <Card className="w-full" data-testid="audio-upload">
      <CardHeader>
        <CardTitle>Compare with licensed songs (optional)</CardTitle>
        <CardDescription>
          Upload the track (WAV, FLAC or MP3, up to 20 MB) to see which licensed reference songs
          sound similar. This is only a hint for the reviewer. The audio is analysed in memory and
          not stored.
        </CardDescription>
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
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={!file || busy || file.size > MAX_BYTES}>
              {busy ? <><Equalizer size="xs" />Analysing…</> : "Analyse audio"}
            </Button>
            <p aria-live="polite" className="text-sm text-muted-foreground">
              {busy && "Analysing audio… (first upload can take ~5 s)"}
            </p>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
