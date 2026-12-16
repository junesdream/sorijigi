"use client";

import { useState, type ChangeEvent } from "react";

import { AudioPlayer } from "@/components/audio/audio-player";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { components } from "@/lib/api-types";
import { formatBytes, formatTrackLength } from "@/lib/format";

type AudioFileInfo = components["schemas"]["AudioFileInfo"];

// AUDIO_MODE=light: what was read from the uploaded file. No similarity and no verdict. The tags
// were written by whoever made the file: shown as plain text, never given to a model.
// What was read is stored with the run, so this card is there on every visit; the audio is not,
// so the player needs the file again (picked here, played from the browser, never uploaded).
export function AudioFileCard({ info, file }: { info: AudioFileInfo; file?: File }) {
  const [again, setAgain] = useState<File | null>(null);
  const playable = file ?? again;

  function pickAgain(event: ChangeEvent<HTMLInputElement>) {
    setAgain(event.target.files?.[0] ?? null);
  }

  const rows: [string, string | null][] = [
    ["Format", info.format],
    ["Length", formatTrackLength(info.duration_s)],
    ["Sample rate", `${info.sample_rate} Hz`],
    ["Channels", info.channels === 1 ? "mono" : info.channels === 2 ? "stereo" : `${info.channels}`],
    ["Bitrate", info.bitrate_kbps ? `${info.bitrate_kbps} kbps` : null],
    ["Size", formatBytes(info.size_bytes)],
    ["Tag: title", info.tags?.title ?? null],
    ["Tag: artist", info.tags?.artist ?? null],
    ["Tag: album", info.tags?.album ?? null],
  ];
  return (
    <Card className="w-full" data-testid="audio-file">
      <CardHeader>
        <CardTitle>Audio file</CardTitle>
        <CardDescription>Read from the uploaded file. The file itself is not stored.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {playable && <AudioPlayer file={playable} />}
        <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-1 text-sm">
          {rows
            .filter(([, value]) => value)
            .map(([label, value]) => (
              <div key={label} className="contents">
                <dt className="text-muted-foreground">{label}</dt>
                <dd className="break-words">{value}</dd>
              </div>
            ))}
        </dl>
        <p className="text-base text-muted-foreground" data-testid="audio-file-note">
          {info.note}
        </p>
        {!file && (
          <div className="flex flex-col gap-2 print:hidden" data-testid="audio-again">
            <Label htmlFor="audio-again" className="font-normal text-muted-foreground">
              {again
                ? "Playing the file you picked. It is not uploaded."
                : "The audio is not stored, so the player needs the file again. Pick it to play " +
                  "it here; it stays in this browser and is not uploaded."}
            </Label>
            <Input
              id="audio-again"
              type="file"
              accept=".wav,.flac,.mp3"
              onChange={pickAgain}
              aria-label="Pick the audio file again to play it"
            />
            {again && again.size !== info.size_bytes && (
              <p role="status" className="text-base text-destructive" data-testid="audio-again-differs">
                This file has a different size than the one that was read (
                {formatBytes(info.size_bytes)}), so it may be another file.
              </p>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
